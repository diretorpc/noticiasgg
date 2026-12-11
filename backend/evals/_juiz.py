"""Resposta de um juiz-IA, comum aos evals: JSON garantido pela API.

Por que JSON e não texto: até 11/12/2026 o juiz escrevia "rotulo: N" em texto
livre, e duas rodadas de revisão acharam grafia nova a cada remendo do leitor
(negrito, acento, preâmbulo, nome da classe igual ao rótulo). Cada uma virava
nota falsa ou alarme falso. Com a saída estruturada (`output_config.format`) a
API garante o JSON no esquema, e a grafia deixa de existir como problema.

A regra que sobra é a mesma de antes: campo ausente ou inválido é None, NUNCA 0.
Zero é a nota perfeita, e juiz que não mediu saía como texto limpo — medida verde
sem medir nada (revisões de 31/08/2026 e de 11/12/2026).
"""
import json

INTEIRO = {"type": "integer"}
LISTA_DE_INTEIROS = {"type": "array", "items": {"type": "integer"}}


def pedido_json(campos: dict) -> dict:
    """Vai no `extra_body` da chamada: o SDK fixado em `requirements.txt`
    (anthropic==0.69.0) é anterior ao parâmetro `output_config`, e a API o aceita
    do mesmo jeito (medido em 11/12/2026 com o Sonnet padrão de `models.py`, no
    0.69.0 e no 0.113.0). Saída estruturada, e não `tool_choice` forçado, porque os
    modelos 5.5 recusam o forçado com 400.

    AO ATUALIZAR O SDK: passar a `output_config=` nomeado e TIRAR o `extra_body`.
    O SDK junta os dois de forma rasa e o `extra_body` vence — um `output_config`
    nomeado (ex.: `effort`) somiria calado (achado 3, 3ª revisão do Apolo)."""
    return {"output_config": {"format": {"type": "json_schema", "schema": {
        "type": "object",
        "properties": campos,
        "required": list(campos),
        "additionalProperties": False,
    }}}}


def texto_da_resposta(resp) -> str:
    """Texto do primeiro bloco de TIPO `text`. Filtrar por "tem `.text`" não basta:
    o SDK fixado monta bloco de tipo que não conhece como `TextBlock`, às vezes com
    `text=None` — e `json.loads(None)` derrubava o eval inteiro (achado 1, 3ª
    revisão do Apolo). Bloco de thinking antes do texto já é pulado por aqui."""
    for bloco in resp.content:
        texto = getattr(bloco, "text", None)
        if getattr(bloco, "type", None) == "text" and isinstance(texto, str):
            return texto
    return ""


def ler_json(resp, campos: dict) -> dict:
    """Cada campo do esquema com valor válido, ou None se o juiz não mediu."""
    vazio = dict.fromkeys(campos)
    # Cortada, a resposta pode trazer contagem PROVISÓRIA legível; recusada, nada.
    if getattr(resp, "stop_reason", None) in ("max_tokens", "refusal"):
        return vazio
    try:
        obj = json.loads(texto_da_resposta(resp))
    except (ValueError, TypeError):
        return vazio
    if not isinstance(obj, dict):
        return vazio
    return {nome: _valido(obj.get(nome), tipo) for nome, tipo in campos.items()}


def _natural(valor) -> bool:
    # `bool` é subclasse de `int` em Python: `True` passaria como contagem 1.
    return isinstance(valor, int) and not isinstance(valor, bool) and valor >= 0


def _valido(valor, tipo: dict):
    if tipo.get("type") == "array":
        ok = isinstance(valor, list) and all(_natural(v) for v in valor)
    else:
        ok = _natural(valor)
    return valor if ok else None
