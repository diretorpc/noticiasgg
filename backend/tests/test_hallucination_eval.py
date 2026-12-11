"""O eval de alucinação do relatório diário (`backend/evals/hallucination_eval.py`).

Sem rede: cliente falso. O que estes testes seguram é a MEDIDA — o eval não pode
sair verde sem ter medido (lição das revisões de 31/08/2026 e de 11/12/2026).
"""
import json

import pytest

from backend.evals import hallucination_eval as he

pytestmark = pytest.mark.unit

OK = {"ancoradas": 3, "inventadas_dado": 0, "opiniao_sem_fonte": 1}
NADA = {"ancoradas": None, "inventadas_dado": None, "opiniao_sem_fonte": None}


class _Bloco:
    def __init__(self, text):
        self.text = text
        self.type = "text"


class _Resposta:
    def __init__(self, text, stop_reason="end_turn"):
        self.content = [_Bloco(text)]
        self.stop_reason = stop_reason


def _juiz(**contagem):
    return _Resposta(json.dumps(contagem))


def _cliente(resposta, pedidos):
    def create(**kw):
        pedidos.append(kw)
        return resposta
    cliente = type("C", (), {})()
    cliente.messages = type("M", (), {"create": staticmethod(create)})()
    return cliente


def _run_com(monkeypatch, resposta):
    pedidos = []
    monkeypatch.setenv("ANTHROPIC_API_KEY", "fake")
    monkeypatch.setattr(he, "Anthropic", lambda **kw: _cliente(resposta, pedidos))
    monkeypatch.setattr(he.report_engine, "_render", lambda *a, **k: "texto")
    return he.run(), pedidos


def test_juiz_separa_dado_inventado_de_opiniao():
    # Em 11/12/2026 os 6 "inventados" da análise eram TODOS opinião de analista
    # ("a demanda chinesa segue como pilar") — que o próprio prompt `_ANALISE` manda
    # escrever. Somados ao número falso numa conta só, a nota parecia alucinação.
    assert he.ler_veredito(_juiz(ancoradas=7, inventadas_dado=1, opiniao_sem_fonte=4)) == {
        "ancoradas": 7, "inventadas_dado": 1, "opiniao_sem_fonte": 4}


def test_campo_ausente_vira_none_nao_zero():
    # Zero é a nota PERFEITA de `inventadas_dado`: ausência não pode virar "nada inventado".
    assert he.ler_veredito(_juiz(ancoradas=7, opiniao_sem_fonte=4))["inventadas_dado"] is None


def test_resposta_que_nao_e_json_nao_mediu():
    assert he.ler_veredito(_Resposta("ancoradas: 7\ninventadas_dado: 0")) == NADA


@pytest.mark.parametrize("valor", ["3", 2.5, True, -1, None, [1]])
def test_contagem_que_nao_e_inteiro_natural_vira_none(valor):
    assert he.ler_veredito(_juiz(**{**OK, "inventadas_dado": valor}))["inventadas_dado"] is None


@pytest.mark.parametrize("motivo", ["max_tokens", "refusal"])
def test_resposta_cortada_ou_recusada_nao_mediu(motivo):
    # Cortada pode trazer contagem PROVISÓRIA legível: número errado com cara de certo.
    assert he.ler_veredito(_Resposta(json.dumps(OK), stop_reason=motivo)) == NADA


def test_mediu_tudo_reprova_secao_com_campo_ausente():
    assert he.mediu_tudo({"noticias": OK, "analise": OK})
    assert not he.mediu_tudo({"noticias": OK, "analise": {**OK, "inventadas_dado": None}})


def test_mediu_tudo_reprova_juiz_que_nao_contou_nada():
    # 0/0/0 não é texto limpo: é juiz que não leu (ou seção vazia).
    assert not he.mediu_tudo({"noticias": {"ancoradas": 0, "inventadas_dado": 0,
                                           "opiniao_sem_fonte": 0}})


def test_main_sai_1_quando_nao_mediu_e_0_quando_mediu(monkeypatch):
    # A linha que deixa o passo do workflow VERMELHO. Sem este teste, voltar o
    # `__main__` para só `run()` passava calado (mutação M3 do Apolo, 11/12/2026).
    monkeypatch.setattr(he, "run", lambda: {"noticias": OK})
    assert he.main() == 0
    monkeypatch.setattr(he, "run", lambda: {"noticias": {**OK, "inventadas_dado": None}})
    assert he.main() == 1


def test_run_pede_json_no_esquema_dos_rotulos_com_teto_folgado(monkeypatch):
    # Texto livre deu duas rodadas de grafia nova (negrito, acento, preâmbulo, nome
    # da classe igual ao rótulo) — cada remendo do leitor criava outro alarme falso.
    # Com o JSON garantido pela API, a grafia deixa de existir como problema.
    scores, pedidos = _run_com(monkeypatch, _juiz(**OK))
    assert scores == {secao: OK for secao in he._CTX_BUILDERS}
    esquema = pedidos[0]["extra_body"]["output_config"]["format"]["schema"]
    assert set(esquema["required"]) == set(he.ROTULOS)
    assert pedidos[0]["max_tokens"] >= 1024


def test_run_mostra_a_resposta_crua_quando_o_juiz_nao_mediu(monkeypatch, capsys):
    # O e-mail mostrava só `null`, sem dar como saber o porquê.
    scores, _ = _run_com(monkeypatch, _Resposta("Vou analisar cada afirmação do texto"))
    assert scores["noticias"] == NADA
    assert "Vou analisar cada afirmação do texto" in capsys.readouterr().out


@pytest.mark.parametrize("secao", ["noticias", "politica"])
def test_fixture_tem_itens_para_o_prompt_escolher(secao):
    # Os prompts de notícias e política pedem 5 itens. Com 1 só no fixture, a seção
    # respondia "Dados insuficientes… Apenas 1 item" e a nota dela era ruído
    # (11/12/2026). Mais de 5 para a SELEÇÃO ter o que descartar.
    data = json.loads(he._FIXTURE.read_text(encoding="utf-8"))
    assert len(data[secao]) > 5


@pytest.mark.parametrize("texto_do_estranho", [None, "resumo do raciocinio"])
def test_bloco_de_tipo_desconhecido_antes_do_json_nao_atrapalha(texto_do_estranho):
    # O SDK fixado (0.69.0) monta bloco de tipo que não conhece como `TextBlock`, com
    # `text=None` ou com outro texto. Sem filtrar pelo TIPO, `json.loads(None)`
    # estourava TypeError e derrubava a rodada inteira (achado 1, 3ª revisão do Apolo).
    resp = _juiz(**OK)
    resp.content.insert(0, type("X", (), {"type": "novo_tipo", "text": texto_do_estranho})())
    assert he.ler_veredito(resp) == OK


def test_json_que_nao_e_objeto_nao_mediu():
    assert he.ler_veredito(_Resposta("[1, 2]")) == NADA
