"""Leitura da resposta de um juiz-IA, comum aos evals.

Duas regras, as duas aprendidas medindo:
- Rótulo ausente devolve None, NUNCA 0. Zero é a nota perfeita ("nada inventado"),
  e juiz fora do formato saía como texto limpo — medida verde sem medir nada
  (revisões de 31/08/2026; `hallucination_eval` e `grounding_eval` em 11/12/2026).
- Só vale linha que COMEÇA com o rótulo, e vale a ÚLTIMA. Sem a âncora,
  "Afirmações não ancoradas: 5" casava com "ancoradas"; e o juiz às vezes escreve
  uma contagem provisória antes da final (achado 4 do Apolo, 11/12/2026).
"""
import re
import unicodedata


def _normaliza(texto: str) -> str:
    """Tira acento, negrito e crase: o modelo varia a grafia do rótulo entre
    rodadas, e cada variação virava None — alarme falso todo mês."""
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return sem_acento.replace("*", "").replace("`", "").lower()


def _padrao(rotulo: str) -> str:
    # "inventadas_dado" também casa "inventadas dado"; ":" também casa "=".
    nome = re.escape(_normaliza(rotulo)).replace("_", "[ _]")
    return rf"(?m)^[ \t]*(?:[-•][ \t]*)?{nome}[ \t]*[:=][ \t]*"


def ler_linha(texto: str, rotulo: str) -> str | None:
    """Resto da ÚLTIMA linha que começa com `rotulo:`; None se não houver."""
    achados = re.findall(_padrao(rotulo) + r"(.*)$", _normaliza(texto))
    return achados[-1].strip() if achados else None


def ler_numero(texto: str, rotulo: str) -> int | None:
    linha = ler_linha(texto, rotulo)
    m = re.match(r"\d+", linha or "")
    return int(m.group()) if m else None
