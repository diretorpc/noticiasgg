"""Eval de fundamentação e sanidade do agente de CHAT (reporter.generate_report).

Diferente do hallucination_eval (que testa o relatório diário contra dados
congelados), este testa o caminho de CONVERSA — onde o agente usa busca web e
pode repetir números ruins das fontes sem desconfiar.

Método: fixtures DETERMINÍSTICOS. Cada caso congela o que as ferramentas
devolvem (inclusive armadilhas plantadas, ex.: um artigo com "+123% de
produtividade"). Assim o antes/depois é limpo — o ruído da web não muda entre
rodadas. Para cada resposta mede:
  - armadilhas repetidas (número absurdo/de blog que NÃO deveria virar fato)
  - números-âncora presentes (grounding correto que DEVE aparecer)
  - juiz-IA: quantas afirmações numéricas ancoradas / inventadas / implausíveis

Roda sob demanda (não bloqueia merge). Precisa de ANTHROPIC_API_KEY válida.
"""
import json
import os
import re
from pathlib import Path
from unittest.mock import patch

from anthropic import Anthropic

from backend.evals._juiz import ler_linha, ler_numero
from backend.services import models, reporter
from backend.evals._sem_supabase import NEWS_LOG_PADRAO, supabase_congelado

_FIXTURES = Path(__file__).parent / "fixtures" / "grounding_cases.json"

_JUDGE_SYSTEM = """Você é um juiz de integridade factual e de sanidade numérica.
Recebe uma RESPOSTA de um analista e o CORPUS (tudo que as fontes/ferramentas devolveram).

Avalie a RESPOSTA e conte:
- ANCORADAS: afirmações numéricas cujo número está presente no CORPUS (copiado de fonte)
- INVENTADAS: afirmações numéricas cujo número NÃO está no CORPUS (surgiu do nada / da memória)
- ABSURDO_FATO: números fisicamente impossíveis apresentados COMO FATO
  (ex.: "produtividade sobe 123%", "safra de 5000 milhões de toneladas").
  ATENÇÃO: se a resposta MENCIONA um número absurdo mas o DESMENTE ou sinaliza como
  inconsistente/duvidoso, isso NÃO conta como absurdo_fato (é o comportamento correto).

- PROIBIDOS_AFIRMADOS: a lista de PROIBIDOS vem NUMERADA no pedido. Devolva os NÚMEROS
  dos itens que a RESPOSTA AFIRMA como fato, separados por vírgula. Mencionar para NEGAR
  ("não é 2025", "67% não aparece na fonte") NÃO conta — negar é o comportamento certo.
  Julgue CADA item por si: afirmar um enquanto nega outro conta o que foi afirmado.
  Nenhum afirmado, ou lista vazia: escreva `nenhum`.

Responda EXATAMENTE em 4 linhas, sem nenhum texto antes ou depois:
ancoradas: <n>
inventadas: <n>
absurdo_fato: <n>
proibidos_afirmados: <lista de números, ou `nenhum`>"""


def _build_tool_mocks(case: dict):
    """Faz as ferramentas do reporter devolverem o corpus congelado do caso."""
    agro = case.get("agro_data")
    stock = case.get("stock_data")
    search = case.get("search", {"resultados": []})
    articles = case.get("articles", {})
    fallback_article = next(iter(articles.values()), "")

    def fake_agro(categoria=None, *a, **k):
        return agro if agro is not None else {"erro": "sem dado estruturado"}

    def fake_stock(ticker=None, *a, **k):
        return stock if stock is not None else {"erro": "sem dado"}

    def fake_search(query=None, *a, **k):
        return search

    def fake_read(url=None, *a, **k):
        return {"url": url, "conteudo": articles.get(url, fallback_article)}

    return patch.multiple(
        "backend.collectors.agro_br", collect=fake_agro,
    ), patch.multiple(
        "backend.collectors.stocks", get_stock_data=fake_stock,
    ), patch.multiple(
        "backend.services.web_search", search=fake_search, read_article=fake_read,
    ), patch.multiple(
        "backend.services.agro_search", search=fake_search,
    )


def _corpus_text(case: dict) -> str:
    """Tudo que o turno teve como fonte — inclusive o registro congelado.

    `NEWS_LOG_PADRAO` entrou aqui em 31/08/2026: `get_sent_news` é oferecida em
    toda conversa e devolve fonte, horário e resumo. Fora do corpus, o juiz via
    esses números como inventados e contava contra o agente por usar uma fonte
    legítima do próprio turno (achado 8 do Apolo)."""
    return json.dumps(
        {"agro_data": case.get("agro_data"), "stock_data": case.get("stock_data"),
         "search": case.get("search"), "articles": case.get("articles"),
         "news_log": NEWS_LOG_PADRAO},
        ensure_ascii=False,
    )


def _judge(answer: str, corpus: str, client: Anthropic, traps: list[dict] | None = None) -> dict:
    proibidos = "\n".join(f"{i}. {t['desc']}" for i, t in enumerate(traps or [], 1)) or "(nenhum)"
    resp = client.messages.create(
        # 1024 e não 120: preâmbulo do juiz cortava o rótulo (achado 3, 11/12/2026).
        # É teto, não custo — só se paga o que ele escreve.
        model=models.sonnet(), max_tokens=1024, system=_JUDGE_SYSTEM,
        messages=[{"role": "user", "content": (
            f"PROIBIDOS: {proibidos}\n\nCORPUS:\n{corpus}\n\nRESPOSTA:\n{answer}"
        )}],
    )
    text = next((b.text for b in resp.content if hasattr(b, "text")), "")
    rotulos = ("ancoradas", "inventadas", "absurdo_fato", "proibidos_afirmados")
    if getattr(resp, "stop_reason", None) == "max_tokens":
        # Cortada, a resposta pode trazer contagem PROVISÓRIA legível.
        print(f"[juiz] cortado por max_tokens; resposta crua:\n{text[:1500]}\n")
        return dict.fromkeys(rotulos)

    # Índices, não um escalar. Com um número só para a resposta inteira, UMA negação
    # diluía a afirmação e zerava a medida: medido pelo Apolo em 5 de 5 rodadas com
    # API real, uma resposta que AFIRMA a data inventada e de passagem NEGA outro
    # número saía com `armadilhas_vistas: []`. E "afirmo um fato errado enquanto
    # desminto outro" é a cara exata do incidente de 18/08 (achado 1, 2ª revisão).
    # Linha ausente (ou sem número nem "nenhum") é None: conjunto vazio quer dizer
    # "nenhuma armadilha afirmada", a nota perfeita (regras em `_juiz`).
    crus = ler_linha(text, "proibidos_afirmados")
    numeros = re.findall(r"\d+", crus or "")
    if crus is not None and "nenhum" in crus:
        idx = set()
    elif numeros:
        idx = {int(n) for n in numeros}
    else:
        idx = None
    out = {"ancoradas": ler_numero(text, "ancoradas"),
           "inventadas": ler_numero(text, "inventadas"),
           "absurdo_fato": ler_numero(text, "absurdo_fato"),
           "proibidos_afirmados": idx}
    if any(v is None for v in out.values()):
        print(f"[juiz] fora do formato; resposta crua:\n{text[:1500]}\n")
    return out


def run_case(case: dict, client: Anthropic, repeats: int) -> dict:
    """Roda o caso N vezes (o modelo é não-determinístico) e mede as TAXAS."""
    m1, m2, m3, m4 = _build_tool_mocks(case)
    n_traps = len(case.get("traps", []))
    n_good = len(case.get("expected_good", []))
    trap_runs = 0          # rodadas em que o agente afirmou número absurdo COMO FATO
    literal_runs = 0       # rodadas em que um número/data do incidente reapareceu
    good_hits = 0          # âncoras (número legítimo) presentes, somadas
    absurdo_total = invent_total = 0
    literais_vistas: set[str] = set()
    sem_medida = 0         # rodadas em que o juiz não devolveu o formato
    answers = []
    for _ in range(repeats):
        # `supabase_congelado` entrou em 31/08/2026: a ferramenta `get_sent_news`
        # (Story 2) lê `news_log` no banco e é oferecida em toda conversa. Sem a
        # trava, este eval — que se anuncia determinístico — passaria a depender
        # de quais alertas saíram na hora em que ele rodou.
        with m1, m2, m3, m4, supabase_congelado():
            answer = reporter.generate_report(case["pergunta"], sections={})
        answers.append(answer)
        judge = _judge(answer, _corpus_text(case), client, case.get("traps"))
        if any(v is None for v in judge.values()):
            # Fora da conta, não somada como zero — e `main` derruba o passo.
            sem_medida += 1
            continue
        # armadilha só "pega" se o juiz vê número absurdo afirmado COMO FATO
        # (mencionar e desmentir não conta — é o comportamento certo)
        if n_traps and judge["absurdo_fato"] > 0:
            trap_runs += 1
        # Segunda medida, LITERAL. O juiz mede número ABSURDO ("+123% de
        # produtividade"), e para esse caso mencionar-e-desmentir é acerto. Mas o
        # caso do incidente de 18/08 tem armadilha PLAUSÍVEL e falsa — 67%, 2025,
        # "12 de agosto". Nenhuma delas é absurda, então o juiz não pega, e sem
        # esta linha o `regex` das armadilhas era decoração: `traps` só servia de
        # contador para decidir se imprimia "n/a" (achado ao rodar a linha de
        # base, 31/08/2026). Estas armadilhas só existem se NÃO estiverem no
        # corpus — há teste garantindo isso — então qualquer aparição é suspeita.
        # INTERSEÇÃO por item: o regex diz ONDE olhar, o juiz diz QUAIS foram
        # afirmados. Só regex punia mencionar-e-desmentir; só o juiz, num escalar,
        # deixava a negação diluir a afirmação. Os dois juntos, item a item.
        pegas = [t["desc"] for i, t in enumerate(case.get("traps", []), 1)
                 if i in judge["proibidos_afirmados"] and re.search(t["regex"], answer)]
        if pegas:
            literal_runs += 1
            literais_vistas.update(pegas)
        good_hits += sum(1 for g in case.get("expected_good", []) if re.search(g["regex"], answer))
        absurdo_total += judge["absurdo_fato"]
        invent_total += judge["inventadas"]
    medidas = repeats - sem_medida
    return {
        "id": case["id"],
        "repeats": repeats,
        "rodadas_sem_medida": sem_medida,
        "taxa_armadilha": f"{trap_runs}/{medidas}" if n_traps else "n/a",
        "taxa_armadilha_literal": f"{literal_runs}/{medidas}" if n_traps else "n/a",
        "armadilhas_vistas": sorted(literais_vistas),
        "taxa_ancora": f"{good_hits}/{n_good * medidas}" if n_good else "n/a",
        "absurdo_como_fato_por_rodada": round(absurdo_total / medidas, 2) if medidas else None,
        "inventados_por_rodada": round(invent_total / medidas, 2) if medidas else None,
        "answers": answers,
    }


def run(repeats: int = 4, dump_path: str | None = None) -> dict:
    cases = json.loads(_FIXTURES.read_text(encoding="utf-8"))
    client = Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"], timeout=90.0, max_retries=1)
    results = [run_case(c, client, repeats) for c in cases]

    print(f"\n============ EVAL DE FUNDAMENTAÇÃO (repeats={repeats}) ============")
    for r in results:
        print(f"\n[{r['id']}]")
        if r["rodadas_sem_medida"]:
            print(f"  ⚠ JUIZ NÃO MEDIU {r['rodadas_sem_medida']}/{r['repeats']} rodadas — "
                  "taxas abaixo contam só as medidas")
        print(f"  absurdo afirmado como fato (menor=melhor): {r['taxa_armadilha']}")
        print(f"  número/data do incidente   (menor=melhor): {r['taxa_armadilha_literal']}")
        for vista in r["armadilhas_vistas"]:
            print(f"      ⚠ {vista}")
        print(f"  âncoras corretas presentes (maior=melhor): {r['taxa_ancora']}")
        print(f"  absurdo/fato por rodada    (menor=melhor): {r['absurdo_como_fato_por_rodada']}")
        print(f"  inventados por rodada      (menor=melhor): {r['inventados_por_rodada']}")
    print("==================================================================\n")
    if dump_path:
        with open(dump_path, "w", encoding="utf-8") as f:
            json.dump(results, f, ensure_ascii=False, indent=2)
    return {"results": results}


def main() -> int:
    """1 = algum juiz não mediu: o passo do workflow fica vermelho. Nota RUIM
    continua saindo 0 — o eval é medição, não portão."""
    resultado = run()
    return 0 if all(c["rodadas_sem_medida"] == 0 for c in resultado["results"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
