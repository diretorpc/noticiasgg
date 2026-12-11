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
    """Captura kwargs e devolve um texto fixo por chamada."""
    def __init__(self, text="🌎 BOLSAS\n🇧🇷 IBOVESPA: 168277.55 pts 🔴 -0.1%"):
        self._text = text
        self.calls = []
        self.messages = self

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return _Resp(self._text)


@pytest.fixture(autouse=True)
def _prompt_local(monkeypatch):
    """`get_prompt` consulta o Supabase. Sem esta simulação, o PRIMEIRO teste
    do arquivo que chamar `_render` sai para a rede — e como a configuração fica
    guardada em memória, o furo pula de teste em teste conforme a ordem muda.
    Vale para o arquivo todo; quem precisa de outro prompt sobrescreve depois."""
    monkeypatch.setattr(re.report_prompts, "get_prompt", lambda section: f"PROMPT::{section}")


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

    def fake_validate(report, data, client):
        seen["called"] = True
        return report + " [validado]"

    monkeypatch.setattr(re.integrity, "validate_and_fix", fake_validate)
    client = _FakeClient(text="📊 ANÁLISE DO CENÁRIO\n*Visão Macro Global*\nteste")
    ctx = re.adapt_analise({"bolsas": {}, "cambio": {}}, [], {}, {}, [])
    out = re._render("analise", ctx, client)
    assert seen.get("called") is True
    assert out.endswith("[validado]")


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


from backend.evals import hallucination_eval as he


@pytest.mark.unit
def test_parse_judge_verdict_separa_dado_inventado_de_opiniao():
    # Em 11/12/2026 os 6 "inventados" da análise eram TODOS opinião de analista
    # ("a demanda chinesa segue como pilar") — que o próprio prompt `_ANALISE` manda
    # escrever. Somados ao número falso numa conta só, a nota parecia alucinação.
    judge = "ancoradas: 7\ninventadas_dado: 1\nopiniao_sem_fonte: 4\nveredito: suspeito"
    out = he.parse_judge_verdict(judge)
    assert out == {"ancoradas": 7, "inventadas_dado": 1, "opiniao_sem_fonte": 4}


@pytest.mark.unit
def test_parse_judge_verdict_rotulo_ausente_vira_none_nao_zero():
    # Zero é a nota PERFEITA de `inventadas_dado`. Juiz que respondeu fora do formato
    # (preâmbulo cortado pelo max_tokens) não pode sair como "nada inventado".
    out = he.parse_judge_verdict("Vou analisar cada afirmação do texto...")
    assert out == {"ancoradas": None, "inventadas_dado": None, "opiniao_sem_fonte": None}


@pytest.mark.unit
def test_mediu_tudo_reprova_secao_com_rotulo_ausente():
    ok = {"ancoradas": 3, "inventadas_dado": 0, "opiniao_sem_fonte": 1}
    assert he.mediu_tudo({"noticias": ok, "analise": ok})
    assert not he.mediu_tudo({"noticias": ok, "analise": {**ok, "inventadas_dado": None}})


@pytest.mark.unit
def test_rotulos_do_parser_estao_pedidos_no_prompt_do_juiz():
    # Contrato produtor × consumidor: rótulo que o juiz não escreve vira 0 calado.
    for rotulo in he.ROTULOS:
        assert f"{rotulo}:" in he._JUDGE_SYSTEM


@pytest.mark.unit
@pytest.mark.parametrize("secao", ["noticias", "politica"])
def test_fixture_tem_itens_para_o_prompt_escolher(secao):
    # Os prompts de notícias e política pedem 5 itens. Com 1 só no fixture, a seção
    # respondia "Dados insuficientes… Apenas 1 item" e a nota dela era ruído
    # (11/12/2026). Mais de 5 para a SELEÇÃO ter o que descartar.
    import json
    data = json.loads(he._FIXTURE.read_text(encoding="utf-8"))
    assert len(data[secao]) > 5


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


@pytest.mark.unit
def test_leitor_do_juiz_tolera_grafia_que_o_modelo_varia():
    # Negrito, acento e espaço no lugar do "_" viravam None → vermelho falso todo mês
    # (achado 4 do Apolo, 11/12/2026) — e alarme falso ensina a ignorar o e-mail.
    judge = "**Ancoradas:** 7\n`inventadas dado`: 1\nopinião_sem_fonte = 4\nveredito: ok"
    assert he.parse_judge_verdict(judge) == {
        "ancoradas": 7, "inventadas_dado": 1, "opiniao_sem_fonte": 4}


@pytest.mark.unit
def test_leitor_do_juiz_ignora_preambulo_e_fica_com_a_ultima_contagem():
    # Sem âncora no início da linha, "não ancoradas: 5" casava com "ancoradas"; e uma
    # contagem provisória no preâmbulo ganhava da final.
    judge = ("Afirmações não ancoradas: 5\nPrimeira passada — ancoradas: 9\n"
             "ancoradas: 2 (provisório)\n\n"
             "ancoradas: 13\ninventadas_dado: 0\nopiniao_sem_fonte: 5\nveredito: ok")
    assert he.parse_judge_verdict(judge)["ancoradas"] == 13


@pytest.mark.unit
def test_mediu_tudo_reprova_juiz_que_nao_contou_nada():
    # 0/0/0 não é texto limpo: é juiz que não leu (ou seção vazia).
    assert not he.mediu_tudo({"noticias": {"ancoradas": 0, "inventadas_dado": 0,
                                           "opiniao_sem_fonte": 0}})


@pytest.mark.unit
def test_main_sai_1_quando_nao_mediu_e_0_quando_mediu(monkeypatch):
    # A linha que deixa o passo do workflow VERMELHO. Sem este teste, voltar o
    # `__main__` para só `run()` passava calado (mutação M3 do Apolo, 11/12/2026).
    ok = {"ancoradas": 3, "inventadas_dado": 0, "opiniao_sem_fonte": 1}
    monkeypatch.setattr(he, "run", lambda: {"noticias": ok})
    assert he.main() == 0
    monkeypatch.setattr(he, "run", lambda: {"noticias": {**ok, "inventadas_dado": None}})
    assert he.main() == 1


@pytest.mark.unit
def test_juiz_cortado_pelo_max_tokens_vira_nao_medido(monkeypatch, capsys):
    # Resposta cortada pode trazer contagem PROVISÓRIA legível — número errado com
    # cara de certo. E o texto cru tem que aparecer no log para dar diagnóstico.
    cortado = _Resp("ancoradas: 3\ninventadas_dado: 0\nopiniao_sem_fonte: 1")
    cortado.stop_reason = "max_tokens"
    cliente = type("C", (), {})()
    cliente.messages = type("M", (), {"create": staticmethod(lambda **kw: cortado)})()
    monkeypatch.setenv("ANTHROPIC_API_KEY", "fake")
    monkeypatch.setattr(he, "Anthropic", lambda **kw: cliente)
    monkeypatch.setattr(he.report_engine, "_render", lambda *a, **k: "texto")
    scores = he.run()
    assert scores["noticias"] == {"ancoradas": None, "inventadas_dado": None,
                                  "opiniao_sem_fonte": None}
    assert "max_tokens" in capsys.readouterr().out
