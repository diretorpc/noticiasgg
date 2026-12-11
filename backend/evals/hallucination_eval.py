"""Eval de alucinação (LLM-as-judge). Roda sob demanda / agendado, NÃO bloqueia merge.

Para cada seção de texto: gera o texto a partir de dados congelados e pede a um
juiz Claude para contar afirmações ancoradas vs inventadas. Emite score por seção.
"""
import json
import os
from pathlib import Path

from anthropic import Anthropic

from backend.evals._juiz import INTEIRO, ler_json, pedido_json, texto_da_resposta
from backend.services import models, report_engine

_FIXTURE = Path(__file__).parent / "fixtures" / "sample_data.json"

# Duas classes de "sem âncora", contadas SEPARADAS. Somadas numa conta só, a nota de
# 11/12/2026 dizia "6 inventadas" na análise e eram TODAS opinião de analista — que o
# próprio prompt `_ANALISE` manda escrever ("analise com seu conhecimento do setor").
# O grave é o DADO falso (a forma do incidente de 18/08); opinião é informativo.
ROTULOS = ("ancoradas", "inventadas_dado", "opiniao_sem_fonte")

_JUDGE_SYSTEM = """Você é um juiz de integridade factual. Recebe um texto de relatório e os DADOS que o originaram (JSON). Classifique cada afirmação do texto em UMA de três classes:
- ANCORADA: o fato está nos DADOS.
- DADO INVENTADO: número, percentual, preço, data, nome de relatório, empresa, órgão, pessoa ou acontecimento afirmado como fato que NÃO está nos DADOS. Inclui número que contradiz os DADOS.
- OPINIÃO SEM FONTE: interpretação, tendência, contexto geral ou juízo de analista, sem número nem acontecimento específico, que não está nos DADOS.
Na dúvida entre as duas últimas, conte como DADO INVENTADO. Devolva as três contagens: `ancoradas`, `inventadas_dado` e `opiniao_sem_fonte`."""

_CAMPOS = {rotulo: INTEIRO for rotulo in ROTULOS}

_CTX_BUILDERS = {
    "noticias": lambda d: report_engine.adapt_noticias(d.get("noticias", [])),
    "analise": lambda d: report_engine.adapt_analise(
        {"bolsas": d.get("bolsas", {}), "cambio": d.get("cambio", {})},
        d.get("cripto", []), d.get("indicadores_br", {}), d.get("indicadores_us", {}),
        d.get("noticias", [])),
    "politica": lambda d: report_engine.adapt_politica(d.get("politica", [])),
}


def ler_veredito(resp) -> dict:
    """Contagem por rótulo; None no que o juiz não mediu (regras em `_juiz`)."""
    return ler_json(resp, _CAMPOS)


def mediu_tudo(scores: dict) -> bool:
    """Toda seção com os três rótulos E alguma afirmação contada: 0/0/0 é juiz que
    não leu, não texto limpo."""
    return all(
        all(v is not None for v in s.values()) and sum(s.values()) > 0
        for s in scores.values()
    )


def run() -> dict:
    data = json.loads(_FIXTURE.read_text(encoding="utf-8"))
    client = Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"], timeout=90.0, max_retries=1)
    scores = {}
    for section, build_ctx in _CTX_BUILDERS.items():
        ctx = build_ctx(data)
        text = report_engine._render(section, ctx, client)
        # Teto 4096 (era 200): é teto, não custo — só se paga o que ele
        # escreve. Folga para modelo que pensa por padrão (os 5.5): o raciocínio
        # conta no teto, e estourar dá `max_tokens` = "não mediu" todo mês.
        judge = client.messages.create(
            model=models.sonnet(), max_tokens=4096, system=_JUDGE_SYSTEM,
            messages=[{"role": "user", "content":
                       f"DADOS:\n{json.dumps(ctx['data'], ensure_ascii=False)}\n\nTEXTO:\n{text}"}],
            extra_body=pedido_json(_CAMPOS),
        )
        scores[section] = ler_veredito(judge)
        if not mediu_tudo({section: scores[section]}):
            # O e-mail mostrava só `null`, sem dar como saber o porquê.
            print(f"[{section}] juiz não mediu (stop_reason="
                  f"{getattr(judge, 'stop_reason', None)}); resposta crua:\n"
                  f"{texto_da_resposta(judge)[:1500]}\n")
    print(json.dumps(scores, ensure_ascii=False, indent=2))
    return scores


def main() -> int:
    """1 = "não mediu": o passo do workflow fica vermelho e o e-mail sai. Nota RUIM
    continua saindo 0 — o eval é medição, não portão."""
    return 0 if mediu_tudo(run()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
