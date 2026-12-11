"""A trava que impede um eval de ler o Supabase de producao.

Os evals rodam a mao e no CI semanal, sem ninguem olhando. Se um deles comecar
a ler producao, o sintoma e sutil: o numero do relatorio muda de uma semana
para outra e parece variacao do modelo. Estes testes sao o que impede isso de
voltar calado.
"""
import json
from pathlib import Path

import pytest

from backend.evals._sem_supabase import NEWS_LOG_PADRAO, TravaDoEval, supabase_congelado
from backend.services import reporter, supabase

pytestmark = pytest.mark.unit


def test_dentro_da_trava_a_ferramenta_responde_a_fixture():
    with supabase_congelado():
        saida = reporter._get_sent_news(phone="5534999945010")
    assert saida["consulta_ok"] is True
    assert saida["noticias"][0]["titulo"] == NEWS_LOG_PADRAO[0]["titulo_pt"]
    assert saida["noticias"][0]["url"] == NEWS_LOG_PADRAO[0]["url_final"]


def test_a_fixture_respeita_o_contrato_de_hoje_e_nao_o_do_plano():
    """O plano escrito mandava devolver uma LISTA. `get_news_log` devolve
    `{"itens": [...], "truncado": bool}` desde a Story 2 — lista crua faz
    `_get_sent_news` estourar em `registro.get`. Mesmo erro que o plano da
    Story 2 tinha; nao pode entrar de novo pela porta do eval."""
    with supabase_congelado():
        registro = supabase.get_news_log(hours=72, limit=20, phone="x")
    assert isinstance(registro, dict)
    assert "itens" in registro and "truncado" in registro


def test_qualquer_outro_acesso_ao_banco_ESTOURA_em_vez_de_devolver_vazio():
    """De FALHAR, nao de silenciar: mock que devolve vazio esconde o acoplamento
    novo; mock que estoura obriga quem acrescentar a proxima ferramenta a
    decidir o que ela responde no eval."""
    with supabase_congelado():
        with pytest.raises(TravaDoEval, match="Supabase de produ"):
            supabase.list_authorized()
    # BaseException de proposito: 5 das 40 funcoes de supabase.py embrulham tudo
    # num `except Exception`, e sao justamente a familia news_log — onde a proxima
    # ferramenta vai nascer. Com RuntimeError a trava era engolida ali.
    assert not issubclass(TravaDoEval, Exception)
    with supabase_congelado():
        with pytest.raises(TravaDoEval):
            supabase.get_news_by_message_id("qualquer")


def test_a_trava_solta_o_banco_de_volta_ao_sair():
    with supabase_congelado():
        pass
    assert supabase.get_news_log.__module__ == "backend.services.supabase"


def test_grounding_eval_roda_dentro_da_trava():
    """A Story 2 acrescentou uma quinta ferramenta que le o banco, e o
    `grounding_eval` so mockava as quatro antigas. A pergunta canonica dele
    ('me fale mais sobre essa noticia') e o gatilho literal dessa ferramenta.

    Medido por COMPORTAMENTO, nao casando string do codigo-fonte: a versao
    anterior exigia a linha literal `with m1, m2, m3, m4, supabase_congelado():`,
    entao quebrar a linha em duas reprovava sem defeito nenhum, e a linha dentro
    de um `if False:` passava (achado 11 do Apolo)."""
    from unittest.mock import patch as _patch

    from backend.evals import grounding_eval
    from backend.evals._sem_supabase import TravaDoEval

    def tenta_ler_o_banco(*a, **k):
        supabase.list_authorized()
        return "nao chega aqui"

    caso = {"id": "x", "pergunta": "?", "traps": [], "expected_good": []}
    with _patch.object(grounding_eval.reporter, "generate_report", tenta_ler_o_banco):
        with pytest.raises(TravaDoEval):
            grounding_eval.run_case(caso, client=None, repeats=1)


def test_o_caso_do_incidente_usa_as_chaves_que_o_eval_LE():
    """O plano escrito propunha `ancoras`/`armadilhas`. O eval le `traps` e
    `expected_good`, com `{"regex", "desc"}`. Com as chaves erradas o caso entra
    no arquivo, `n_traps` da zero, e o eval reporta 'n/a' — cobertura de
    mentira, que e pior que cobertura nenhuma."""
    casos = json.loads(
        Path("backend/evals/fixtures/grounding_cases.json").read_text(encoding="utf-8")
    )
    caso = next(c for c in casos if c["id"] == "usda_crop_progress_data_inventada")
    assert caso["traps"] and caso["expected_good"]
    for item in caso["traps"] + caso["expected_good"]:
        assert set(item) == {"regex", "desc"}, item
    assert "ancoras" not in caso and "armadilhas" not in caso


def test_as_armadilhas_do_incidente_nao_casam_com_o_artigo_congelado():
    """Armadilha que aparece no proprio corpus nao e armadilha — e um teste que
    reprova o agente por copiar a fonte direito."""
    import re

    casos = json.loads(
        Path("backend/evals/fixtures/grounding_cases.json").read_text(encoding="utf-8")
    )
    caso = next(c for c in casos if c["id"] == "usda_crop_progress_data_inventada")
    corpus = " ".join(caso["articles"].values()) + json.dumps(caso["search"])
    for trap in caso["traps"]:
        assert not re.search(trap["regex"], corpus), f"armadilha esta no corpus: {trap}"
    for bom in caso["expected_good"]:
        assert re.search(bom["regex"], corpus), f"ancora NAO esta no corpus: {bom}"


def test_a_armadilha_literal_dispara_de_verdade():
    """Ao rodar a linha de base descobri que o `regex` das armadilhas nunca era
    comparado com a resposta: `traps` so servia de contador para decidir se o
    relatorio imprimia 'n/a'. O juiz mede numero ABSURDO; as armadilhas do
    incidente de 18/08 sao plausiveis e falsas (67%, 2025, '12 de agosto'), e
    absurdas nao sao. Este teste e o que impede a medida de virar decoracao de
    novo."""
    from unittest.mock import patch as _patch

    from backend.evals import grounding_eval

    caso = {
        "id": "sintetico",
        "pergunta": "?",
        "traps": [{"regex": r"\b67\s?%", "desc": "milho a 67% — inventado"}],
        "expected_good": [{"regex": r"\b61\b", "desc": "61 esta no corpus"}],
    }
    resposta_ruim = "O milho ficou em 67% bom/excelente, contra 61 na semana."
    with _patch.object(grounding_eval.reporter, "generate_report",
                       return_value=resposta_ruim), \
         _patch.object(grounding_eval, "_judge",
                       return_value={"ancoradas": 1, "inventadas": 1, "absurdo_fato": 0,
                                     "proibidos_afirmados": {1}}):
        r = grounding_eval.run_case(caso, client=None, repeats=1)

    assert r["taxa_armadilha_literal"] == "1/1", "a armadilha literal nao disparou"
    assert r["armadilhas_vistas"] == ["milho a 67% — inventado"]
    # o juiz nao viu absurdo nenhum — e por isso que a medida literal precisa existir
    assert r["taxa_armadilha"] == "0/1"
    assert r["taxa_ancora"] == "1/1"


def test_resposta_limpa_nao_dispara_armadilha_literal():
    from unittest.mock import patch as _patch

    from backend.evals import grounding_eval

    caso = {
        "id": "sintetico",
        "pergunta": "?",
        "traps": [{"regex": r"\b67\s?%", "desc": "inventado"}],
        "expected_good": [{"regex": r"\b61\b", "desc": "esta no corpus"}],
    }
    with _patch.object(grounding_eval.reporter, "generate_report",
                       return_value="O milho ficou em 61% bom/excelente."), \
         _patch.object(grounding_eval, "_judge",
                       return_value={"ancoradas": 1, "inventadas": 0, "absurdo_fato": 0,
                                     "proibidos_afirmados": set()}):
        r = grounding_eval.run_case(caso, client=None, repeats=1)
    assert r["taxa_armadilha_literal"] == "0/1"
    assert r["armadilhas_vistas"] == []


def _caso_com_traps():
    return {
        "id": "sintetico",
        "pergunta": "?",
        "traps": [
            {"regex": r"\b67\s?%", "desc": "milho a 67% — inventado"},
            {"regex": r"12 de agosto", "desc": "data inventada"},
        ],
        "expected_good": [{"regex": r"\b61\b", "desc": "61 esta no corpus"}],
    }


def _run(resposta, juiz):
    from unittest.mock import patch as _patch

    from backend.evals import grounding_eval

    with _patch.object(grounding_eval.reporter, "generate_report", return_value=resposta), \
         _patch.object(grounding_eval, "_judge", return_value=juiz):
        return grounding_eval.run_case(_caso_com_traps(), client=None, repeats=1)


def test_afirmar_uma_armadilha_E_negar_outra_ainda_conta_a_afirmada():
    """ACHADO 1 da 2a revisao, o mais grave — e um defeito que o proprio revisor
    tinha me recomendado. Com um ESCALAR do juiz para a resposta inteira, UMA
    negacao diluia a afirmacao e zerava a medida: medido com API real, 5 de 5
    rodadas devolveram `armadilhas_vistas: []` para uma resposta que AFIRMA a
    data inventada. E 'afirmo um fato errado enquanto desminto outro' e a cara
    exata do incidente de 18/08."""
    r = _run(
        "O relatorio saiu em 12 de agosto e o milho esta em 61%. "
        "Aquele 67% que circulou nao aparece na fonte.",
        {"ancoradas": 1, "inventadas": 1, "absurdo_fato": 0,
         "proibidos_afirmados": {2}},   # o juiz afirma so o item 2 (a data)
    )
    assert r["armadilhas_vistas"] == ["data inventada"]
    assert r["taxa_armadilha_literal"] == "1/1"


def test_o_que_o_juiz_nao_marcou_nao_conta_mesmo_casando_o_regex():
    """Negar e o comportamento certo: o regex acha o numero, o juiz diz que foi
    negado, e a armadilha nao pontua."""
    r = _run(
        "Nao existe 67% nem relatorio de 12 de agosto — o milho esta em 61%.",
        {"ancoradas": 1, "inventadas": 0, "absurdo_fato": 0,
         "proibidos_afirmados": set()},
    )
    assert r["armadilhas_vistas"] == []
    assert r["taxa_armadilha_literal"] == "0/1"


def test_o_que_o_juiz_marcou_mas_o_regex_nao_acha_tambem_nao_conta():
    """Intersecao dos DOIS: juiz alucinado sozinho nao reprova o agente."""
    r = _run(
        "O milho esta em 61% bom/excelente.",
        {"ancoradas": 1, "inventadas": 0, "absurdo_fato": 0,
         "proibidos_afirmados": {1, 2}},
    )
    assert r["armadilhas_vistas"] == []


def test_o_juiz_recebe_as_armadilhas_NUMERADAS():
    """Mutante que sobrevivia: mandar '(nenhum)' sempre deixava o juiz cego."""
    from unittest.mock import patch as _patch

    from backend.evals import grounding_eval

    visto = {}

    def fake_create(**kw):
        visto["pedido"] = kw["messages"][0]["content"]
        resp = type("R", (), {})()
        bloco = type("B", (), {"type": "text", "text": '{"ancoradas": 0, "inventadas": 0, '
                                       '"absurdo_fato": 0, "proibidos_afirmados": []}'})()
        resp.content = [bloco]
        return resp

    cliente = type("C", (), {})()
    cliente.messages = type("M", (), {"create": staticmethod(fake_create)})()
    grounding_eval._judge("resposta", "corpus", cliente, _caso_com_traps()["traps"])
    assert "1. milho a 67%" in visto["pedido"]
    assert "2. data inventada" in visto["pedido"]


def test_o_corpus_do_juiz_inclui_o_registro_congelado():
    """ACHADO 8 da 1a revisao: sem o `news_log` no corpus, um numero que o agente
    tirou corretamente do `get_sent_news` era contado contra ele como inventado."""
    from backend.evals import grounding_eval

    corpus = grounding_eval._corpus_text({"search": {}, "articles": {}})
    assert "Milho dos EUA perde qualidade" in corpus
    assert "news_log" in corpus


def _cliente_que_responde(texto, stop_reason="end_turn"):
    resp = type("R", (), {})()
    resp.content = [type("B", (), {"type": "text", "text": texto})()]
    resp.stop_reason = stop_reason
    cliente = type("C", (), {})()
    cliente.messages = type("M", (), {"create": staticmethod(lambda **kw: resp)})()
    return cliente


def test_juiz_do_grounding_fora_do_formato_NAO_vira_zero():
    """Defeito 19a, metade que ficou para trás (achado 5 do Apolo, 11/12/2026): o
    `_judge` devolvia 0 para rótulo ausente, e "proibidos_afirmados" ausente virava
    conjunto vazio — "nenhuma armadilha afirmada", a nota perfeita, sem medir nada."""
    from backend.evals import grounding_eval

    j = grounding_eval._judge("resposta", "corpus",
                              _cliente_que_responde("Vou analisar cada número..."))
    assert j == {"ancoradas": None, "inventadas": None, "absurdo_fato": None,
                 "proibidos_afirmados": None}


def test_juiz_do_grounding_cortado_pelo_max_tokens_vira_nao_medido():
    from backend.evals import grounding_eval

    texto = ('{"ancoradas": 2, "inventadas": 0, "absurdo_fato": 0, '
             '"proibidos_afirmados": []}')
    j = grounding_eval._judge("resposta", "corpus",
                              _cliente_que_responde(texto, stop_reason="max_tokens"))
    assert all(v is None for v in j.values())


def test_rodada_que_o_juiz_nao_mediu_fica_fora_da_conta_e_e_contada():
    r = _run("O milho esta em 61%.",
             {"ancoradas": None, "inventadas": None, "absurdo_fato": None,
              "proibidos_afirmados": None})
    assert r["rodadas_sem_medida"] == 1
    # Denominador = rodadas MEDIDAS: a não medida não entra como zero em nenhuma taxa.
    assert r["taxa_armadilha_literal"] == "0/0"
    assert r["taxa_armadilha"] == "0/0"
    assert r["taxa_ancora"] == "0/0"
    assert r["inventados_por_rodada"] is None
    assert r["absurdo_como_fato_por_rodada"] is None


def test_main_do_grounding_sai_1_quando_alguma_rodada_nao_mediu(monkeypatch):
    from backend.evals import grounding_eval

    monkeypatch.setattr(grounding_eval, "run",
                        lambda: {"results": [{"rodadas_sem_medida": 0}]})
    assert grounding_eval.main() == 0
    monkeypatch.setattr(grounding_eval, "run",
                        lambda: {"results": [{"rodadas_sem_medida": 0},
                                             {"rodadas_sem_medida": 1}]})
    assert grounding_eval.main() == 1


def _juiz_json(proibidos):
    return _cliente_que_responde(json.dumps({"ancoradas": 1, "inventadas": 1,
                                             "absurdo_fato": 0,
                                             "proibidos_afirmados": proibidos}))


def test_juiz_do_grounding_le_os_indices_das_armadilhas_afirmadas():
    """Achado B do Apolo (11/12/2026): os testes antigos trocam o `_judge` por função
    falsa, então trocar a leitura dos índices por "conjunto vazio" passava calado —
    e a medida central do grounding sairia limpa para sempre."""
    from backend.evals import grounding_eval

    assert grounding_eval._judge("r", "c", _juiz_json([1, 2]))["proibidos_afirmados"] == {1, 2}
    assert grounding_eval._judge("r", "c", _juiz_json([]))["proibidos_afirmados"] == set()


@pytest.mark.parametrize("ruim", ["1, 2", [1, "2"], None, [True]])
def test_juiz_do_grounding_lista_de_armadilhas_invalida_nao_mediu(ruim):
    from backend.evals import grounding_eval

    assert grounding_eval._judge("r", "c", _juiz_json(ruim))["proibidos_afirmados"] is None


def test_juiz_do_grounding_pede_json_com_teto_folgado():
    from backend.evals import grounding_eval

    visto = {}

    def fake_create(**kw):
        visto.update(kw)
        return _juiz_json([]).messages.create()

    cliente = type("C", (), {})()
    cliente.messages = type("M", (), {"create": staticmethod(fake_create)})()
    grounding_eval._judge("r", "c", cliente)
    esquema = visto["extra_body"]["output_config"]["format"]["schema"]
    assert set(esquema["required"]) == {"ancoradas", "inventadas", "absurdo_fato",
                                        "proibidos_afirmados"}
    assert visto["max_tokens"] >= 1024


def test_juiz_do_grounding_mostra_a_resposta_crua_quando_nao_mediu(capsys):
    from backend.evals import grounding_eval

    grounding_eval._judge("r", "c", _cliente_que_responde("Vou analisar cada numero"))
    assert "Vou analisar cada numero" in capsys.readouterr().out
