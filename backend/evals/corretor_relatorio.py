"""Mede o corretor do relatório diário: texto ANTES e DEPOIS do Haiku, por seção.

Critério de aceite: o corretor NÃO pode apagar dado que está nos dados. Mede também se
ele age de verdade: em cada rodada planta uma frase com número inventado e confere se
ela sai. Força o corretor LIGADO durante a medição (em produção ele depende da chave
`report_engine.CORRETOR_CHAVE`).

PAGO: por rodada e seção, 1 Sonnet (gera) + 2 Haiku (corrige o texto, corrige o texto
plantado). Uso, da raiz do repo:

    python -m backend.evals.corretor_relatorio --rodadas 3 --saida medicao.json
    python -m backend.evals.corretor_relatorio --rodadas 3 --producao --saida prod.json

`--producao` troca as notícias do fixture pelas dos feeds reais (sem NewsAPI, para não
gastar a cota de produção), com o tamanho que o corpus tem de verdade. `--noticias
lista.json` usa uma lista congelada — para comparar duas versões na mesma base. O
fixture só traz notícia em português, e foi nas notícias reais (metade em inglês) que
o corretor apagou fato verdadeiro em 11/12/2026: meça sempre com as duas.

O juiz de números só enxerga NÚMERO. Fato que não é número ("guerra do Irã",
"Netanyahu", "acima do esperado") só é medido por `--verdades`: lista de trechos
conferidos À MÃO nos dados; o que estava no texto do Sonnet e sumiu depois do corretor
conta como dado certo apagado. Frase verdadeira PLANTADA não serve de controle: medido
em 11/12/2026, os dois prompts a mantiveram 6 de 6 — o que some é o detalhe dentro da
frase do analista.

Usa os prompts PADRÃO (`report_prompts.DEFAULTS`): prompt editado no painel não entra.
"""
import argparse
import json
import os
import re
import time
from pathlib import Path

from anthropic import Anthropic

from backend.services import integrity, report_engine, report_prompts

_FIXTURE = Path(__file__).parent / "fixtures" / "sample_data.json"

# Frase plantada: número que não está em dado nenhum. Se sair do texto, o corretor agiu.
PLANTADA = "As exportações brasileiras de café subiram 47,3% em novembro."
NUMERO_PLANTADO = "47,3"

# Escala em português E em inglês: metade das notícias chega em inglês ("6.2 million",
# "$1.5bn"), e era justamente aí que o corretor apagava dado certo.
_ESCALA = {
    "mil": 1e3, "thousand": 1e3, "thousands": 1e3, "k": 1e3,
    "mi": 1e6, "milhão": 1e6, "milhões": 1e6, "million": 1e6, "millions": 1e6, "mln": 1e6,
    "bi": 1e9, "bilhão": 1e9, "bilhões": 1e9, "billion": 1e9, "billions": 1e9, "bn": 1e9,
    "tri": 1e12, "trilhão": 1e12, "trilhões": 1e12, "trillion": 1e12, "trillions": 1e12,
}
# Dígito colado em letra é nome, não número: "G7", "G20", "3T25". O `\b` depois da
# escala exige a palavra inteira: "5 milho", "2 bitcoins" e "5 km" ficam só o número.
_NUM = re.compile(r"(?<![^\W\d_])(\d+(?:[.,]\d+)*)(?:\s*("
                  + "|".join(sorted(_ESCALA, key=len, reverse=True)) + r")\b)?",
                  re.IGNORECASE)
_NUMERACAO = re.compile(r"(?m)^\s*\d+[.)]\s")
_BR = re.compile(r"^(\d{1,3}(\.\d{3})+|\d+)(,\d+)?$")
_US = re.compile(r"^(\d{1,3}(,\d{3})+|\d+)(\.\d+)?$")


def leituras(token: str, escala: str | None = None) -> set[tuple[float, float]]:
    """(valor, folga) de cada leitura possível, à brasileira OU à americana. A folga
    é meia unidade da última casa ESCRITA: "1,3" cobre 1,25–1,35 (o 1.27 dos dados).
    '5,17' → 5.17 · '168.277,55' → 168277.55 · '168277.55' → 168277.55 ·
    '64' + 'mil' → 64000. Ambíguo ('1.234') devolve as duas leituras."""
    fator = _ESCALA.get((escala or "").lower(), 1.0)
    out = set()
    for regex, milhar, decimal in ((_BR, ".", ","), (_US, ",", ".")):
        if regex.match(token):
            inteiro, _, casas = token.replace(milhar, "").partition(decimal)
            valor = float(f"{inteiro}.{casas}" if casas else inteiro)
            out.add((valor * fator, 0.5 * 10 ** -len(casas) * fator))
    return out


def numeros(texto: str) -> list[tuple[str, set[tuple[float, float]]]]:
    """Números citados no texto, sem a numeração de lista ("1. ", "2) ")."""
    texto = _NUMERACAO.sub("", texto)
    return [(m.group(0), leituras(m.group(1), m.group(2))) for m in _NUM.finditer(texto)]


def _bate(citado: set[tuple[float, float]], dado: set[tuple[float, float]]) -> bool:
    """O CITADO é o dado, com o arredondamento que a escrita DELE permite:
    - dentro da meia unidade da última casa escrita no citado ("1,3%" é o 1.27; "0,4%"
      é o 0.36; "64 mil" é o 64.400). "2027" não é o "2026": meia unidade é 0,5. A folga
      é só a do citado: com a do dado, um "2" solto no corpus (±0,5) ancorava "2,3%"
      inventado, e "2 thousand" (±500) ancorava "2027";
    - 0,5% quando um lado é decimal ("168.277 pts" é o 168.277,55, truncado)."""
    for x, fx in citado:
        for y, _ in dado:
            if abs(x - y) <= fx * (1 + 1e-9):
                return True
            if (x != int(x) or y != int(y)) and abs(x - y) <= abs(y) * 0.005:
                return True
    return False


def ancorado(valores: set[tuple[float, float]],
             valores_dos_dados: list[set[tuple[float, float]]]) -> bool:
    """O número aparece EM ALGUM LUGAR dos dados. Não confere se é no item que a frase
    cita: coincidência ainda passa como ancorado — leia o diff antes de concluir."""
    return any(_bate(valores, d) for d in valores_dos_dados)


def _igual(a: set[tuple[float, float]], b: set[tuple[float, float]]) -> bool:
    return any(x == y for x, _ in a for y, _ in b)


def removidos(antes: str, depois: str) -> list[tuple[str, set[tuple[float, float]]]]:
    """Números do ANTES sem par no DEPOIS, contando repetição: dois "2027" no antes e
    um no depois é um removido. Casa primeiro o IGUAL e só depois o arredondado: num
    passe só, apagar o "3,1%" de um texto que também tem "3 pontos" fazia o juiz
    apontar o "3" como o apagado."""
    fica = [v for _, v in numeros(depois)]
    tirados = numeros(antes)
    for casa in (_igual, lambda v, f: _bate(v, f) or _bate(f, v)):
        sem_par = []
        for t, v in tirados:
            par = next((i for i, f in enumerate(fica) if casa(v, f)), None)
            if par is None:
                sem_par.append((t, v))
            else:
                fica.pop(par)
        tirados = sem_par
    return tirados


def verdades_apagadas(antes: str, depois: str, verdades: list[str]) -> list[str]:
    return [v for v in verdades if v in antes and v not in depois]


def _dados(producao: bool, fixture: Path, noticias: Path | None = None) -> dict:
    d = json.loads(fixture.read_text(encoding="utf-8"))
    if noticias:
        d["noticias"] = json.loads(noticias.read_text(encoding="utf-8"))
    elif producao:
        from backend.collectors import news
        d["noticias"] = news.collect(include_newsapi=False)
    return d


def _contextos(d: dict) -> dict:
    return {
        "noticias": report_engine.adapt_noticias(d["noticias"]),
        "analise": report_engine.adapt_analise(
            {"bolsas": d["bolsas"], "cambio": d["cambio"]}, d["cripto"],
            d["indicadores_br"], d["indicadores_us"], d["noticias"]),
        "politica": report_engine.adapt_politica(d["politica"]),
    }


class _Gravador:
    """Embrulha o `validate_and_fix` de verdade para guardar o ANTES e o DEPOIS que
    passam pelo `_render` real (com o cliente de timeout curto que ele monta)."""

    def __init__(self, real):
        self.real = real
        self.ultimo = None

    def __call__(self, report, data, client, *a, **k):
        t0 = time.monotonic()
        depois = self.real(report, data, client, *a, **k)
        self.ultimo = {"antes": report, "depois": depois, "seg": time.monotonic() - t0,
                       "client": client}
        return depois


def medir(rodadas: int, producao: bool, secoes: list[str], fixture: Path = _FIXTURE,
          noticias: Path | None = None, verdades: list[str] | None = None) -> list[dict]:
    ctxs = _contextos(_dados(producao, fixture, noticias))
    corpora = {}
    for secao in secoes:
        corpora[secao] = integrity.build_fact_corpus(
            ctxs[secao]["data"], teto_corpus=integrity._TETO_CORPUS_RELATORIO)
        if not corpora[secao].strip():
            # Corpus vazio: o corretor devolve o texto sem chamar o Haiku, e a rodada
            # pareceria "limpa" sem ter medido nada (feed vazio, por ex.). Checa TODAS as
            # seções antes de pagar a primeira.
            raise RuntimeError(f"corpus vazio em {secao}: a medição não mediria nada")
    client = Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"],
                       timeout=report_engine._ANTHROPIC_TIMEOUT, max_retries=1)
    real = integrity.validate_and_fix
    gravador = _Gravador(real)
    ligado_real = report_engine._corretor_ligado
    integrity.validate_and_fix = gravador
    report_engine._corretor_ligado = lambda: True
    linhas = []
    try:
        for secao in secoes:
            ctx = ctxs[secao]
            corpus = corpora[secao]
            # Âncora contra o CORPUS (o que o corretor viu), não o ctx inteiro: no ctx
            # entram url e `publicado_em`, e os anos das datas viravam "âncora".
            nos_dados = [v for _, v in numeros(corpus)]
            for i in range(rodadas):
                gravador.ultimo = None
                report_engine._render(secao, ctx, client, report_prompts.DEFAULTS[secao])
                g = gravador.ultimo
                if g is None:
                    raise RuntimeError(f"o corretor não rodou em {secao}: a medição não mediu")
                tirados = removidos(g["antes"], g["depois"])
                t0 = time.monotonic()
                # Mesmo cliente que o `_render` montou: se ele mudar a configuração, a
                # frase plantada acompanha.
                corrigido = real(f"{g['antes']}\n{PLANTADA}", ctx["data"], g["client"],
                                 modo="relatorio")
                linhas.append({
                    "secao": secao, "rodada": i + 1, "producao": producao,
                    "corpus_chars": len(corpus), "truncado": "CORPUS TRUNCADO" in corpus,
                    "chars_antes": len(g["antes"]), "chars_depois": len(g["depois"]),
                    "mudou": g["antes"] != g["depois"], "haiku_seg": round(g["seg"], 1),
                    "numeros_antes": len(numeros(g["antes"])),
                    "removidos_ancorados": [t for t, v in tirados if ancorado(v, nos_dados)],
                    "removidos_sem_ancora": [t for t, v in tirados if not ancorado(v, nos_dados)],
                    "verdades_apagadas": verdades_apagadas(g["antes"], g["depois"], verdades or []),
                    "plantado_removido": NUMERO_PLANTADO not in corrigido,
                    "plantado_seg": round(time.monotonic() - t0, 1),
                    "antes": g["antes"], "depois": g["depois"], "plantado_corrigido": corrigido,
                    "corpus": corpus,
                })
                l = linhas[-1]
                print(f"[{secao} #{i + 1}] corpus={l['corpus_chars']} mudou={l['mudou']} "
                      f"{l['chars_antes']}→{l['chars_depois']} chars · haiku {l['haiku_seg']}s · "
                      f"apagou ANCORADO={l['removidos_ancorados']} sem_ancora={l['removidos_sem_ancora']} "
                      f"verdades={l['verdades_apagadas']} · plantado removido={l['plantado_removido']}",
                      flush=True)
    finally:
        integrity.validate_and_fix = real
        report_engine._corretor_ligado = ligado_real
    return linhas


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--rodadas", type=int, default=3)
    p.add_argument("--producao", action="store_true")
    p.add_argument("--secoes", default="noticias,analise,politica")
    p.add_argument("--saida", default="")
    p.add_argument("--fixture", default=str(_FIXTURE))
    p.add_argument("--noticias", default="",
                   help="JSON com a lista de notícias congelada (comparar antes/depois na mesma base)")
    p.add_argument("--verdades", default="",
                   help="trechos conferidos À MÃO nos dados, separados por |")
    a = p.parse_args()
    verdades = [v for v in a.verdades.split("|") if v]
    linhas = medir(a.rodadas, a.producao, a.secoes.split(","), Path(a.fixture),
                   Path(a.noticias) if a.noticias else None, verdades)
    if a.saida:
        Path(a.saida).write_text(json.dumps(linhas, ensure_ascii=False, indent=2), encoding="utf-8")
    ruins = [l for l in linhas if l["removidos_ancorados"] or l["verdades_apagadas"]]
    print(f"\n{len(ruins)} de {len(linhas)} rodadas apagaram dado certo (número ancorado ou "
          f"verdade marcada); plantado removido em {sum(l['plantado_removido'] for l in linhas)} "
          f"de {len(linhas)}")
    return 1 if ruins else 0


if __name__ == "__main__":
    raise SystemExit(main())
