"""Eval de alucinação (LLM-as-judge). Roda sob demanda / agendado, NÃO bloqueia merge.

Para cada seção de texto: gera o texto a partir de dados congelados e pede a um
juiz Claude para contar afirmações ancoradas vs inventadas. Emite score por seção.
"""
import json
import os
import re as _re
from pathlib import Path

from anthropic import Anthropic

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
Na dúvida entre as duas últimas, conte como DADO INVENTADO. Responda EXATAMENTE em 4 linhas:
ancoradas: <número>
inventadas_dado: <número>
opiniao_sem_fonte: <número>
veredito: <suspeito se inventadas_dado > 0, senão ok>"""

_CTX_BUILDERS = {
    "noticias": lambda d: report_engine.adapt_noticias(d.get("noticias", [])),
    "analise": lambda d: report_engine.adapt_analise(
        {"bolsas": d.get("bolsas", {}), "cambio": d.get("cambio", {})},
        d.get("cripto", []), d.get("indicadores_br", {}), d.get("indicadores_us", {}),
        d.get("noticias", [])),
    "politica": lambda d: report_engine.adapt_politica(d.get("politica", [])),
}


def parse_judge_verdict(text: str) -> dict:
    """Rótulo ausente vira None, nunca 0: zero é a nota PERFEITA de `inventadas_dado`,
    e juiz fora do formato (preâmbulo cortado pelo max_tokens) sairia como "nada
    inventado" — medida verde sem medir nada (lição das revisões de 31/08/2026)."""
    def _num(label):
        m = _re.search(rf"{label}:\s*(\d+)", text, _re.IGNORECASE)
        return int(m.group(1)) if m else None
    return {rotulo: _num(rotulo) for rotulo in ROTULOS}


def mediu_tudo(scores: dict) -> bool:
    return all(v is not None for s in scores.values() for v in s.values())


def run() -> dict:
    data = json.loads(_FIXTURE.read_text(encoding="utf-8"))
    client = Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"], timeout=90.0, max_retries=1)
    scores = {}
    for section, build_ctx in _CTX_BUILDERS.items():
        ctx = build_ctx(data)
        text = report_engine._render(section, ctx, client)
        judge = client.messages.create(
            model=models.sonnet(), max_tokens=200, system=_JUDGE_SYSTEM,
            messages=[{"role": "user", "content":
                       f"DADOS:\n{json.dumps(ctx['data'], ensure_ascii=False)}\n\nTEXTO:\n{text}"}],
        )
        verdict_text = next((b.text for b in judge.content if hasattr(b, "text")), "")
        scores[section] = parse_judge_verdict(verdict_text)
    print(json.dumps(scores, ensure_ascii=False, indent=2))
    return scores


if __name__ == "__main__":
    # Saída 1 = "não mediu": o passo do workflow fica vermelho e o e-mail sai. Nota
    # RUIM continua saindo 0 — o eval é medição, não portão.
    raise SystemExit(0 if mediu_tudo(run()) else 1)
