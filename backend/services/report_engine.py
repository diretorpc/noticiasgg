import datetime as _dt
import json
import logging
import os

from backend.collectors import (
    market, crypto, indicators_us, indicators_br, news,
    commodities_br, politics_br,
)
from backend.services import config, report_prompts, integrity, models
from backend.services.secrets_mask import sanitize_error

logger = logging.getLogger("noticiasgg")

_ANTHROPIC_TIMEOUT = 90.0
# O corretor roda DEPOIS do texto pronto, dentro do cron de 300 s que atende os
# usuários em fila. Herdando o cliente do gerador (90 s x 2 tentativas = 180 s), um
# Haiku travado numa seção atrasaria o envio de todo mundo que vem depois. Estourou,
# sai o texto sem correção (`validate_and_fix` devolve o original). Mesma lição do
# validador do chat (`reporter._VALIDATOR_TIMEOUT`, achado 7 do Apolo). O valor difere
# do chat (15 s) de propósito: aqui o corpus é bem maior e o Haiku reescreve a seção
# inteira — pior caso medido em 11/12/2026 com notícias reais: 7,9 s na análise.
_VALIDATOR_TIMEOUT = 30.0
TEXT_SECTIONS = ("noticias", "analise", "politica")

# Chave em `agent_config` (Supabase) que liga o corretor nas seções de texto. Desligado
# por padrão: medido em 11/12/2026 com notícias reais, o corretor ainda apagava fato
# VERDADEIRO vindo de fonte em inglês em 7 de 18 chamadas ("guerra do Irã", "safra
# 2026/27") — ver o PR deste conserto. Ligar muda o que vai ao WhatsApp de todos os
# usuários; é decisão do Matheus, e desligar de volta é apagar a linha (sem deploy).
CORRETOR_CHAVE = "report.corretor_ligado"


def _corretor_ligado() -> bool:
    # `is True`: só o booleano liga. Uma string "false" na tabela não pode ligar.
    return config.get(CORRETOR_CHAVE, False) is True


_MAX_TOKENS = {
    "commodities": 1024, "bolsas": 1024, "cambio_cripto": 1024,
    "noticias": 1024, "analise": 1500, "politica": 1200,
}


def _safe_dict(val) -> dict:
    """Descarta o coletor inteiro se ele falhou por completo ({"erro": ...}
    no topo). Do que sobrar, descarta também cada ENTRADA individual que
    carrega erro: um coletor que degrada por série (indicators_us,
    indicators_br — uma série cai, as outras seguem) não tinha esse filtro,
    então texto de erro HTTP entrava cru no prompt do relatório (achado 5,
    revisão 18/08/2026 — 4ª rodada). Só um nível de profundidade: cobre
    indicators_us/indicators_br/commodities (dict de série→dado); bolsas/cambio
    de `market_out` (dois níveis: categoria→símbolo→dado) não são alcançados
    por este filtro — não fazia parte do achado, e filtrar errado ali
    esconderia a categoria inteira em vez do símbolo que falhou."""
    if not isinstance(val, dict) or "erro" in val:
        return {}
    return {k: v for k, v in val.items() if not (isinstance(v, dict) and "erro" in v)}


def _safe_list(val) -> list:
    return val if isinstance(val, list) else []


def adapt_bolsas(market_out: dict) -> dict:
    return {"data": {"bolsas": _safe_dict(market_out).get("bolsas", {})}}


def adapt_commodities(comm_out: dict) -> dict:
    return {"data": {"commodities": _safe_dict(comm_out)}}


def adapt_cambio_cripto(market_out: dict, crypto_out: list) -> dict:
    return {"data": {
        "cambio": _safe_dict(market_out).get("cambio", {}),
        "cripto": _safe_list(crypto_out),
    }}


def adapt_noticias(news_out: list) -> dict:
    return {"data": {"noticias": _safe_list(news_out)}}


def adapt_analise(market_out: dict, crypto_out: list, ind_br: dict,
                  ind_us: dict, news_out: list) -> dict:
    m = _safe_dict(market_out)
    return {"data": {
        "bolsas": m.get("bolsas", {}),
        "cambio": m.get("cambio", {}),
        "cripto": _safe_list(crypto_out),
        "indicadores_br": _safe_dict(ind_br),
        "indicadores_us": _safe_dict(ind_us),
        "noticias": _safe_list(news_out),
    }}


def adapt_politica(politics_out: list) -> dict:
    return {"data": {"politica": _safe_list(politics_out)}}


def _safe_collect(fn):
    """Gêmeo de reporter._safe_collect — chokepoint do caminho de relatório
    agendado (json.dumps(ctx) vira o prompt de toda seção). Mascara aqui de
    novo mesmo que cada coletor já se proteja: é o único ponto que os
    coletores de _collect atravessam sempre (achado 3, revisão 18/08/2026 —
    4ª rodada; DRY com reporter._safe_collect, mesma justificativa)."""
    try:
        return fn()
    except Exception as e:
        return {"erro": sanitize_error(e)}


def _collect(section: str) -> dict:
    if section == "bolsas":
        return adapt_bolsas(_safe_collect(market.collect))
    if section == "commodities":
        return adapt_commodities(_safe_collect(commodities_br.collect))
    if section == "cambio_cripto":
        return adapt_cambio_cripto(_safe_collect(market.collect), _safe_collect(crypto.collect))
    if section == "noticias":
        return adapt_noticias(_safe_collect(news.collect))
    if section == "analise":
        return adapt_analise(
            _safe_collect(market.collect), _safe_collect(crypto.collect),
            _safe_collect(indicators_br.collect), _safe_collect(indicators_us.collect),
            _safe_collect(news.collect),
        )
    if section == "politica":
        return adapt_politica(_safe_collect(politics_br.collect))
    raise KeyError(section)


def _render(section: str, ctx: dict, client, prompt: str | None = None) -> str:
    prompt = prompt or report_prompts.get_prompt(section)
    resp = client.messages.create(
        model=models.sonnet(),
        max_tokens=_MAX_TOKENS[section],
        system=prompt,
        messages=[{"role": "user",
                   "content": json.dumps(ctx, ensure_ascii=False, default=str)}],
    )
    text = ""
    for block in resp.content:
        if hasattr(block, "text"):
            text = block.text
            break
    if section in TEXT_SECTIONS and _corretor_ligado():
        # O corretor é rede, não ponto de quebra: qualquer falha nele entrega o texto
        # sem correção, em vez de derrubar a seção inteira no cron.
        try:
            validador = client.with_options(timeout=_VALIDATOR_TIMEOUT, max_retries=0)
            text = integrity.validate_and_fix(text, ctx.get("data", {}), validador,
                                              modo="relatorio")
        except Exception as e:
            logger.warning("report_engine: corretor falhou em %s: %s", section,
                           sanitize_error(e))
    return text


_SECTION_ORDER = ("commodities", "bolsas", "cambio_cripto", "noticias", "analise", "politica")
DEFAULT_SECTIONS = {s: True for s in _SECTION_ORDER}

_BRT = _dt.timezone(_dt.timedelta(hours=-3))


def _current_greeting() -> str:
    h = _dt.datetime.now(_BRT).hour
    if 5 <= h < 12:
        return "Bom dia"
    if h < 18:
        return "Boa tarde"
    return "Boa noite"


def _greeting_header(user: dict) -> str:
    data = _dt.datetime.now(_BRT).strftime("%d/%m/%Y")
    nome = (user.get("name") or "").strip()
    saud = _current_greeting()
    if nome:
        return f"{saud}, *{nome.split()[0]}*! | {data}"
    return f"{saud}! | {data}"


def generate_sections(sections: dict | None, user: dict, client=None) -> list[str]:
    if client is None:
        from anthropic import Anthropic
        client = Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"],
                           timeout=_ANTHROPIC_TIMEOUT, max_retries=1)
    active = sections if sections is not None else DEFAULT_SECTIONS
    messages: list[str] = []
    for section in _SECTION_ORDER:
        if not active.get(section):
            continue
        try:
            ctx = _collect(section)
            text = _render(section, ctx, client)
            if text and text.strip():
                messages.append(text.strip())
        except Exception:
            logger.exception("report_engine: seção falhou: %s", section)
    if messages:
        messages[0] = f"{_greeting_header(user)}\n\n{messages[0]}"
    return messages


def preview_section(section: str, prompt: str | None, client=None) -> str:
    if section not in _SECTION_ORDER:
        raise KeyError(section)
    if client is None:
        from anthropic import Anthropic
        client = Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"],
                           timeout=_ANTHROPIC_TIMEOUT, max_retries=1)
    ctx = _collect(section)
    return _render(section, ctx, client, prompt)
