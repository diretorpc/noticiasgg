import json
from pathlib import Path

import pytest
from backend.services import models
from backend.services import report_engine as re

# Arquivo sem nenhuma chamada de rede (medido rodando o arquivo isolado).
# O marcador vale para todos os testes abaixo e coloca este arquivo no
# portao do CI, que roda `pytest backend -m unit`.
pytestmark = pytest.mark.unit


class _Block:
    def __init__(self, text):
        self.text = text
        self.type = "text"


class _Resp:
    def __init__(self, text):
        self.content = [_Block(text)]


class _FakeClient:
    """Captura kwargs e devolve um texto fixo por chamada.

    `with_options` devolve OUTRO objeto (que grava na mesma lista): devolvendo `self`,
    trocar o cliente do corretor pelo do gerador passava em todos os testes (mutação
    executada pelo Apolo, 11/12/2026). `de_quem` diz qual cliente fez cada chamada."""
    def __init__(self, text="🌎 BOLSAS\n🇧🇷 IBOVESPA: 168277.55 pts 🔴 -0.1%"):
        self._text = text
        self.calls = []
        self.de_quem = []
        self.origem = "gerador"
        self.messages = self

    def create(self, **kwargs):
        self.calls.append(kwargs)
        self.de_quem.append(self.origem)
        return _Resp(self._text)

    def with_options(self, **kwargs):
        filho = _FakeClient(self._text)
        filho.calls, filho.de_quem, filho.origem = self.calls, self.de_quem, "validador"
        self.options = kwargs
        return filho


@pytest.fixture(autouse=True)
def _prompt_local(monkeypatch):
    """`get_prompt` consulta o Supabase. Sem esta simulação, o PRIMEIRO teste
    do arquivo que chamar `_render` sai para a rede — e como a configuração fica
    guardada em memória, o furo pula de teste em teste conforme a ordem muda.
    Vale para o arquivo todo; quem precisa de outro prompt sobrescreve depois.
    A chave do corretor também mora no Supabase: aqui ela vem LIGADA, e quem testa
    o desligado sobrescreve."""
    monkeypatch.setattr(re.report_prompts, "get_prompt", lambda section: f"PROMPT::{section}")
    monkeypatch.setattr(re, "_corretor_ligado", lambda: True)


@pytest.mark.unit
def test_render_uses_section_prompt_and_returns_text():
    client = _FakeClient()
    ctx = re.adapt_bolsas({"bolsas": {"IBOVESPA": {"preco": 168277.55, "variacao_pct": -0.1}}})
    out = re._render("bolsas", ctx, client)
    assert "IBOVESPA" in out
    assert client.calls[0]["model"] == models.sonnet()
    # prompt da seção pedida (e não o de outra seção) foi usado como system
    assert client.calls[0]["system"] == "PROMPT::bolsas"


@pytest.mark.unit
def test_render_text_section_runs_validator(monkeypatch):
    seen = {}

    def fake_validate(report, data, client, **kw):
        seen["called"] = True
        seen["modo"] = kw.get("modo")
        return report + " [validado]"

    monkeypatch.setattr(re.integrity, "validate_and_fix", fake_validate)
    client = _FakeClient(text="📊 ANÁLISE DO CENÁRIO\n*Visão Macro Global*\nteste")
    ctx = re.adapt_analise({"bolsas": {}, "cambio": {}}, [], {}, {}, [])
    out = re._render("analise", ctx, client)
    assert seen.get("called") is True
    assert seen["modo"] == "relatorio"
    assert out.endswith("[validado]")


_FIXTURE = Path(__file__).resolve().parents[1] / "evals" / "fixtures" / "sample_data.json"


def _ctx_do_fixture(section: str) -> dict:
    """Pelos adaptadores DE VERDADE: se eles trocarem de chave de novo, o teste vê.
    Foi a troca de `ea8be05` (20/06/2026) que desligou o corretor em silêncio."""
    d = json.loads(_FIXTURE.read_text(encoding="utf-8"))
    if section == "noticias":
        return re.adapt_noticias(d["noticias"])
    if section == "politica":
        return re.adapt_politica(d["politica"])
    return re.adapt_analise({"bolsas": d["bolsas"], "cambio": d["cambio"]}, d["cripto"],
                            d["indicadores_br"], d["indicadores_us"], d["noticias"])


@pytest.mark.unit
@pytest.mark.parametrize("section", ["noticias", "analise", "politica"])
def test_render_corretor_chama_o_haiku_nas_secoes_de_texto(section):
    """Sem função falsa no `validate_and_fix`: o teste antigo provava que ele era
    CHAMADO, e ele foi chamado todo dia desde 20/06 sem nunca agir. Notícias e
    política não têm marcador 📊 — quem liga o corretor é a seção, não o texto."""
    # A análise vai COM o marcador 📊: mesmo com ele o corretor não agia, porque o
    # corpus saía vazio (chaves em inglês x dados em português).
    texto = {
        "noticias": "📰 NOTÍCIAS\n1. *Refinaria atingida* — 42 drones (AP)",
        "analise": "📊 ANÁLISE DO CENÁRIO\n*Visão Macro Global*\nIBOVESPA a 168277.55 pts.",
        "politica": "🏛️ POLÍTICA\n1. *Lula no G7* — cúpula com 42 países (BBC)",
    }[section]
    client = _FakeClient(text=texto)
    out = re._render(section, _ctx_do_fixture(section), client)
    assert len(client.calls) == 2, "o Haiku não foi chamado: o corretor não agiu"
    assert client.calls[0]["model"] == models.sonnet()
    assert client.calls[1]["model"] == models.haiku()
    assert out == texto
    d = json.loads(_FIXTURE.read_text(encoding="utf-8"))
    corpus = client.calls[1]["messages"][0]["content"]
    lista = d["politica"] if section == "politica" else d["noticias"]
    assert lista[0]["titulo"] in corpus
    if section == "analise":
        assert "IBOVESPA" in corpus and "USD/BRL" in corpus


@pytest.mark.unit
def test_corpus_le_toda_chave_que_os_adaptadores_de_texto_mandam():
    """Trava da doença, não do sintoma: chave nova num `adapt_*` de seção de texto
    que o corpus não lê tem que reprovar aqui, e não sumir calada por 6 meses."""
    noticia = [{"titulo": "t", "fonte": "f", "resumo": "r"}]
    ctxs = [
        re.adapt_noticias(noticia),
        re.adapt_politica(noticia),
        re.adapt_analise({"bolsas": {"IBOV": {"preco": 1}}, "cambio": {"USD/BRL": {"preco": 5}}},
                         [{"simbolo": "BTC"}], {"selic": 1}, {"cpi": 1}, noticia),
    ]
    for ctx in ctxs:
        for chave, valor in ctx["data"].items():
            assert valor, f"fixture vazia para {chave}"
            corpus = re.integrity.build_fact_corpus({chave: valor})
            assert corpus.strip(), f"o corpus não lê a chave '{chave}' do relatório"


@pytest.mark.unit
def test_render_corretor_ve_o_resumo_e_a_fonte():
    """O número da notícia mora no `resumo`, não no título. Corpus só de títulos
    faria o corretor APAGAR dado certo ("6,2 milhões de toneladas")."""
    ctx = re.adapt_noticias([{
        "titulo": "China amplia compras de soja brasileira", "fonte": "Bloomberg",
        "resumo": "Importações somaram 6,2 milhões de toneladas, alta de 8% sobre julho.",
    }])
    client = _FakeClient(text="📰 NOTÍCIAS\n1. *China compra 6,2 milhões de t* (Bloomberg)")
    re._render("noticias", ctx, client)
    corpus = client.calls[1]["messages"][0]["content"]
    assert "6,2 milhões de toneladas" in corpus
    assert "Bloomberg" in corpus


@pytest.mark.unit
def test_render_corretor_nao_herda_o_timeout_do_gerador():
    """O cliente do relatório tem 90 s e 1 retentativa (180 s de cauda). O corretor
    roda depois do texto pronto, dentro do cron de 300 s que atende todos os
    usuários em fila: herdar aquilo deixaria um Haiku travado derrubar o envio
    de quem vem depois — mesma lição do validador do chat (achado 7 do Apolo)."""
    client = _FakeClient(text="🏛️ POLÍTICA\n1. *Lula no G7* (BBC)")
    re._render("politica", _ctx_do_fixture("politica"), client)
    assert client.options == {"timeout": re._VALIDATOR_TIMEOUT, "max_retries": 0}
    assert client.de_quem == ["gerador", "validador"]
    assert re._VALIDATOR_TIMEOUT < re._ANTHROPIC_TIMEOUT


@pytest.mark.unit
def test_corretor_desligado_entrega_o_texto_do_sonnet_sem_chamar_o_haiku(monkeypatch):
    monkeypatch.setattr(re, "_corretor_ligado", lambda: False)
    client = _FakeClient(text="📰 NOTÍCIAS\n1. *Refinaria atingida* (AP)")
    out = re._render("noticias", _ctx_do_fixture("noticias"), client)
    assert out == "📰 NOTÍCIAS\n1. *Refinaria atingida* (AP)"
    assert client.de_quem == ["gerador"]


@pytest.mark.unit
@pytest.mark.parametrize("valor,ligado", [
    (None, False), (False, False), ("true", False), ("sim", False), (1, False), (True, True),
])
def test_chave_do_corretor_so_liga_com_booleano(monkeypatch, valor, ligado):
    """Desligado por padrão: o merge não muda o relatório diário (cron, painel). Só `true` (o
    booleano do JSON) liga — texto ou número na tabela não podem ligar por engano."""
    monkeypatch.undo()
    monkeypatch.setattr(re.config, "get",
                        lambda chave, padrao: padrao if valor is None else valor)
    assert re._corretor_ligado() is ligado


@pytest.mark.unit
def test_falha_no_corretor_nao_derruba_a_secao():
    """Sem `with_options` (ou qualquer erro no corretor), a seção sai sem correção:
    antes desta proteção, `generate_sections` devolvia [] e a seção sumia."""
    class _SemOpcoes(_FakeClient):
        def with_options(self, **kwargs):
            raise AttributeError("with_options")

    client = _SemOpcoes(text="🏛️ POLÍTICA\n1. *Lula no G7* (BBC)")
    out = re._render("politica", _ctx_do_fixture("politica"), client)
    assert out == "🏛️ POLÍTICA\n1. *Lula no G7* (BBC)"
    assert client.de_quem == ["gerador"]


@pytest.mark.unit
def test_render_data_section_skips_validator(monkeypatch):
    def fail_validate(*a, **k):
        raise AssertionError("validator não deve rodar em seção de dados")

    monkeypatch.setattr(re.integrity, "validate_and_fix", fail_validate)
    client = _FakeClient()
    ctx = re.adapt_bolsas({"bolsas": {}})
    re._render("bolsas", ctx, client)  # não deve levantar


@pytest.mark.unit
def test_collect_bolsas_uses_adapter(monkeypatch):
    monkeypatch.setattr(re.market, "collect",
                        lambda: {"bolsas": {"IBOVESPA": {"preco": 1, "variacao_pct": 2}}, "cambio": {}})
    ctx = re._collect("bolsas")
    assert ctx == {"data": {"bolsas": {"IBOVESPA": {"preco": 1, "variacao_pct": 2}}}}


@pytest.mark.unit
def test_collect_tolerates_collector_failure(monkeypatch):
    def boom():
        raise RuntimeError("down")

    monkeypatch.setattr(re.commodities_br, "collect", boom)
    ctx = re._collect("commodities")
    assert ctx == {"data": {"commodities": {}}}


import datetime as _dt


@pytest.mark.unit
def test_generate_sections_orders_and_prefixes_greeting(monkeypatch):
    monkeypatch.setattr(re, "_collect", lambda s: {"data": {}})
    monkeypatch.setattr(re, "_render", lambda s, ctx, client: f"CORPO::{s}")

    class _FixedDate(_dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 6, 19, 7, 0, 0, tzinfo=tz)

    monkeypatch.setattr(re._dt, "datetime", _FixedDate)

    out = re.generate_sections({"bolsas": True, "analise": True}, {"name": "Gustavo Mouro"},
                               client=object())
    assert len(out) == 2
    # ordem fixa: bolsas vem antes de analise
    assert out[0].endswith("CORPO::bolsas")
    assert out[1] == "CORPO::analise"
    # saudação só na 1ª mensagem, com primeiro nome e data
    assert out[0].startswith("Bom dia, *Gustavo*! | 19/06/2026")
    assert "Bom dia" not in out[1]


@pytest.mark.unit
def test_generate_sections_omits_failed_section(monkeypatch):
    monkeypatch.setattr(re, "_collect", lambda s: {"data": {}})

    def render(s, ctx, client):
        if s == "bolsas":
            raise RuntimeError("claude down")
        return f"CORPO::{s}"

    monkeypatch.setattr(re, "_render", render)
    out = re.generate_sections({"bolsas": True, "commodities": True}, {"name": "X"}, client=object())
    assert out == [f"{re._greeting_header({'name': 'X'})}\n\nCORPO::commodities"]


@pytest.mark.unit
def test_generate_sections_none_uses_all(monkeypatch):
    monkeypatch.setattr(re, "_collect", lambda s: {"data": {}})
    monkeypatch.setattr(re, "_render", lambda s, ctx, client: f"CORPO::{s}")
    out = re.generate_sections(None, {"name": "X"}, client=object())
    assert len(out) == len(re._SECTION_ORDER)


@pytest.mark.unit
def test_greeting_header_without_name():
    h = re._greeting_header({"name": ""})
    assert "*" not in h  # sem nome em negrito
    assert "|" in h      # mantém a data


@pytest.mark.unit
def test_preview_section_uses_given_prompt(monkeypatch):
    monkeypatch.setattr(re, "_collect", lambda section: {"data": {"x": 1}})
    client = _FakeClient(text="SAIDA GERADA")
    text = re.preview_section("bolsas", "PROMPT_OVERRIDE", client=client)
    assert text == "SAIDA GERADA"
    assert client.calls[0]["system"] == "PROMPT_OVERRIDE"


@pytest.mark.unit
def test_preview_section_falls_back_to_stored_prompt(monkeypatch):
    monkeypatch.setattr(re, "_collect", lambda section: {"data": {"x": 1}})
    monkeypatch.setattr(re.report_prompts, "get_prompt", lambda section: "STORED_PROMPT")
    client = _FakeClient(text="qualquer")
    re.preview_section("bolsas", None, client=client)
    assert client.calls[0]["system"] == "STORED_PROMPT"


@pytest.mark.unit
def test_preview_section_unknown_section_raises():
    with pytest.raises(KeyError):
        re.preview_section("inexistente", "P", client=_FakeClient())


# ---------- modo sombra do corretor (11/12/2026) ----------
# O usuário recebe o texto do Sonnet INTOCADO; o corretor roda depois de todos os
# envios do cron e o antes/depois vai para a tabela `corretor_sombra`.

def _sombra_com(monkeypatch, telefones):
    real = re.config.get
    monkeypatch.setattr(re.config, "get",
                        lambda k, d: telefones if k == re.SOMBRA_CHAVE else real(k, d))


def _gera(monkeypatch, telefones, phone="5511", corretor=False):
    monkeypatch.setattr(re, "_corretor_ligado", lambda: corretor)
    _sombra_com(monkeypatch, telefones)
    monkeypatch.setattr(re, "_collect", lambda s: {"data": {"noticias": [{"titulo": s}]}})
    client = _FakeClient("  TEXTO DO SONNET  ")
    sombra = []
    out = re.generate_sections({"bolsas": True, "noticias": True},
                               {"phone": phone, "name": ""}, client=client, sombra=sombra)
    return out, sombra, client


@pytest.mark.unit
def test_sombra_junta_so_secao_de_texto_e_nao_muda_o_que_vai_ao_usuario(monkeypatch):
    out, sombra, client = _gera(monkeypatch, ["5511"])
    assert out[-1] == "TEXTO DO SONNET"
    assert client.de_quem == ["gerador", "gerador"]  # nenhum Haiku durante o envio
    assert sombra == [("noticias", "TEXTO DO SONNET", {"noticias": [{"titulo": "noticias"}]})]


@pytest.mark.unit
@pytest.mark.parametrize("valor,entra", [
    (None, False), ("5511", False), ({"5511": True}, False), (["5599"], False),
    ([], False), (["5511"], True),
])
def test_sombra_so_para_telefone_da_lista(monkeypatch, valor, entra):
    _, sombra, _ = _gera(monkeypatch, valor)
    assert bool(sombra) is entra


@pytest.mark.unit
def test_sombra_nao_roda_com_o_corretor_ligado(monkeypatch):
    """Ligado, o texto enviado já passou pelo corretor: a sombra mediria o corrigido."""
    _, sombra, client = _gera(monkeypatch, ["5511"], corretor=True)
    assert sombra == []
    assert "validador" in client.de_quem


@pytest.mark.unit
def test_sombra_sem_lista_do_cron_nao_junta_nada(monkeypatch):
    """`/api/admin` chama `generate_sections` sem `sombra`: nada muda nesse caminho."""
    monkeypatch.setattr(re, "_corretor_ligado", lambda: False)
    _sombra_com(monkeypatch, ["5511"])
    monkeypatch.setattr(re, "_collect", lambda s: {"data": {}})
    out = re.generate_sections({"noticias": True}, {"phone": "5511", "name": ""},
                               client=_FakeClient("TEXTO"))
    assert out[-1].endswith("TEXTO")


def _grava(monkeypatch, resposta=True):
    gravadas = []
    monkeypatch.setattr(re.supabase, "log_corretor_sombra",
                        lambda row: gravadas.append(row) or resposta)
    return gravadas


_ANTES = "📰 NOTÍCIAS\n1. *Copom mantém Selic* pela terceira reunião seguida (Valor)"
_DADOS = {"noticias": [{"titulo": "Copom mantém Selic", "fonte": "Valor",
                        "publicado_em": _dt.datetime(2026, 12, 11, 9, 0)}]}


@pytest.mark.unit
def test_rodar_sombra_grava_antes_saida_e_depois(monkeypatch):
    gravadas = _grava(monkeypatch)
    client = _FakeClient("📰 NOTÍCIAS\n1. *Copom mantém Selic* (Valor)")
    assert re.rodar_sombra([("noticias", _ANTES, _DADOS)], client=client) == 1
    row = gravadas[0]
    assert row["secao"] == "noticias" and row["antes"] == _ANTES
    assert row["saida_haiku"] == "📰 NOTÍCIAS\n1. *Copom mantém Selic* (Valor)"
    assert row["depois"] == row["saida_haiku"]
    assert row["erro"] is None
    assert client.de_quem == ["validador"]
    assert client.options == {"timeout": re._VALIDATOR_TIMEOUT, "max_retries": 0}
    # vai como JSON ao PostgREST: data vira texto, não derruba o insert
    json.dumps(row)
    assert row["dados"]["noticias"][0]["publicado_em"] == "2026-12-11 09:00:00"


@pytest.mark.unit
def test_rodar_sombra_separa_piso_rejeitado_de_nada_a_corrigir(monkeypatch):
    """`depois == antes` sozinho não diz se o Haiku concordou ou se o piso de
    tamanho jogou fora a resposta dele; `saida_haiku` diz."""
    gravadas = _grava(monkeypatch)
    re.rodar_sombra([("noticias", _ANTES, _DADOS)], client=_FakeClient("ok"))
    assert gravadas[0]["saida_haiku"] == "ok"
    assert gravadas[0]["depois"] == _ANTES


@pytest.mark.unit
def test_rodar_sombra_falha_do_haiku_fica_gravada(monkeypatch):
    gravadas = _grava(monkeypatch)

    class _Fora(_FakeClient):
        def create(self, **kwargs):
            raise RuntimeError("Haiku fora do ar: https://x/?api_key=sk-segredo")

        def with_options(self, **kwargs):
            return self

    assert re.rodar_sombra([("noticias", _ANTES, _DADOS)], client=_Fora()) == 1
    row = gravadas[0]
    assert "Haiku fora do ar" in row["erro"]
    assert "sk-segredo" not in row["erro"]  # erro de fornecedor já vazou chave aqui
    assert row["saida_haiku"] is None and row["depois"] == _ANTES


@pytest.mark.unit
@pytest.mark.parametrize("folga,roda", [("haiku", False), ("haiku_e_gravacao", False),
                                        ("sobra", True)])
def test_rodar_sombra_so_roda_o_que_cabe_no_prazo_do_cron(monkeypatch, folga, roda):
    """A reserva cobre o Haiku E a gravação: só o Haiku (30 s) deixava a gravação
    com retry (até 31 s) passar dos 300 s da Vercel (achado médio do Apolo, 11/12).
    E com folga ela RODA: uma checagem que sempre pula passaria calada."""
    import time
    gravadas = _grava(monkeypatch)
    client = _FakeClient("📰 NOTÍCIAS\n1. *Copom mantém Selic* (Valor)")
    resta = {"haiku": re._VALIDATOR_TIMEOUT + 1, "haiku_e_gravacao": re._RESERVA_SOMBRA - 1,
             "sobra": re._RESERVA_SOMBRA + 5}[folga]
    assert re.rodar_sombra([("noticias", _ANTES, _DADOS)], client=client,
                           ate=time.monotonic() + resta) == int(roda)
    assert len(gravadas) == int(roda)


@pytest.mark.unit
def test_reserva_da_sombra_cobre_o_pior_caso_da_gravacao():
    # supabase._client: timeout 15 s, e o _RetryTransport repete uma vez após 0,5 s;
    # `log_corretor_sombra` pode tentar duas vezes (com e sem os dados).
    assert re._RESERVA_SOMBRA >= re._VALIDATOR_TIMEOUT + 2 * (15 + 0.5 + 15)


@pytest.mark.unit
def test_rodar_sombra_grava_por_que_o_haiku_parou(monkeypatch):
    """Cortado por limite grava `stop_reason`: sem ele, a saída pela metade parecia
    "piso rejeitou" na análise."""
    gravadas = _grava(monkeypatch)

    class _Cortado(_FakeClient):
        def create(self, **kwargs):
            r = _Resp("📰 NOTÍCIAS\n1. *Copom mantém Selic* pela terc")
            r.stop_reason = "max_tokens"
            return r

        def with_options(self, **kwargs):
            return self

    re.rodar_sombra([("noticias", _ANTES, _DADOS)], client=_Cortado())
    assert gravadas[0]["stop_reason"] == "max_tokens"
    assert gravadas[0]["depois"] == _ANTES


@pytest.mark.unit
def test_rodar_sombra_vazia_nao_cria_cliente(monkeypatch):
    monkeypatch.setattr(re, "_cliente", lambda: pytest.fail("criou cliente sem nada a medir"))
    assert re.rodar_sombra([]) == 0


@pytest.mark.unit
def test_rodar_sombra_conta_so_o_que_gravou(monkeypatch):
    _grava(monkeypatch, resposta=False)
    assert re.rodar_sombra([("noticias", _ANTES, _DADOS)], client=_FakeClient("x" * 40)) == 0


@pytest.mark.unit
def test_rodar_sombra_falha_numa_secao_nao_leva_as_outras(monkeypatch):
    gravadas = _grava(monkeypatch)
    real = re.integrity.validate_and_fix

    def quebra_na_primeira(texto, *a, **k):
        if texto == "primeira":
            raise AttributeError("dado fora do formato")
        return real(texto, *a, **k)

    monkeypatch.setattr(re.integrity, "validate_and_fix", quebra_na_primeira)
    pend = [("noticias", "primeira", _DADOS), ("noticias", _ANTES, _DADOS)]
    assert re.rodar_sombra(pend, client=_FakeClient("x" * 40)) == 2
    assert "dado fora do formato" in gravadas[0]["erro"]
    assert gravadas[0]["depois"] == "primeira"
    assert gravadas[1]["erro"] is None
