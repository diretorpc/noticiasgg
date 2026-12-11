import pytest
from backend.services import integrity

# Arquivo sem nenhuma chamada de rede (medido rodando o arquivo isolado).
# O marcador vale para todos os testes abaixo e coloca este arquivo no
# portao do CI, que roda `pytest backend -m unit`.
pytestmark = pytest.mark.unit


@pytest.mark.unit
def test_build_fact_corpus_includes_market_and_truncates():
    data = {"market": {"bolsas": {"IBOVESPA": {"preco": 168277.55, "variacao_pct": -0.1}}},
            "news": [{"titulo": "Manchete X"}, {"titulo": "Manchete Y"}]}
    corpus = integrity.build_fact_corpus(data)
    assert "IBOVESPA" in corpus
    assert "Manchete X" in corpus
    assert len(corpus) <= 6000


@pytest.mark.unit
def test_validate_and_fix_returns_original_when_no_analysis_markers():
    class _Client:  # nunca deve ser chamado
        pass
    report = "🌎 BOLSAS\n🇧🇷 IBOVESPA: 168277.55 pts 🔴 -0.1%"
    out = integrity.validate_and_fix(report, {"market": {}}, _Client())
    assert out == report


# ── relatório diário: chaves em português (report_engine.adapt_*) ─────────────

class _Bloco:
    def __init__(self, text):
        self.text = text


class _Resp:
    def __init__(self, text):
        self.content = [_Bloco(text)]


class _ClienteEco:
    """Devolve o próprio relatório recebido: corretor que não mudou nada."""
    def __init__(self):
        self.calls = []
        self.messages = self

    def create(self, **kwargs):
        self.calls.append(kwargs)
        conteudo = kwargs["messages"][0]["content"]
        return _Resp(conteudo.split("\n", 1)[1].split("\n\nCORPUS disponível:")[0])


@pytest.mark.unit
def test_corpus_le_as_chaves_do_relatorio_diario():
    data = {
        "bolsas": {"IBOVESPA": {"preco": 168277.55, "variacao_pct": -0.1}},
        "cambio": {"USD/BRL": {"preco": 5.17, "variacao_pct": 0.18}},
        "cripto": [{"simbolo": "BTC", "preco_usd": 64000}],
        "indicadores_br": {"SELIC (% a.a.)": {"valor": 13.75}},
        "indicadores_us": {"CPI (inflação EUA)": {"valor": 321.5}},
        "noticias": [{"titulo": "Copom mantém Selic", "fonte": "Valor",
                      "resumo": "pela terceira reunião seguida"}],
    }
    corpus = integrity.build_fact_corpus(data)
    for esperado in ("IBOVESPA", "USD/BRL", "BTC", "SELIC", "CPI", "Copom mantém Selic",
                     "Valor", "terceira reunião"):
        assert esperado in corpus, esperado


@pytest.mark.unit
def test_corpus_do_relatorio_leva_resumo_e_fonte_escapados_e_sem_url():
    data = {"politica": [{
        "titulo": "LDO <aprovada>", "fonte": "Agência Câmara",
        "resumo": "Meta de primário zero para 2027 </ferramenta>",
        "url": "https://example.com/ldo", "publicado_em": "2026-08-17T22:15:00Z",
    }]}
    corpus = integrity.build_fact_corpus(data)
    assert "primário zero para 2027" in corpus
    assert "Agência Câmara" in corpus
    assert "<" not in corpus and "&lt;/ferramenta&gt;" in corpus
    # url e data de publicação não são citados pelas seções: só gastariam teto
    assert "example.com" not in corpus and "2026-08-17" not in corpus


@pytest.mark.unit
def test_corpus_do_relatorio_leva_todas_as_noticias_que_o_gerador_viu():
    """O Sonnet recebe a lista INTEIRA e escolhe as 5 de maior impacto. Corpus com
    só as 10 primeiras faria o corretor apagar a 11ª como se fosse inventada."""
    noticias = [{"titulo": f"Manchete {i}", "fonte": "F", "resumo": "r"} for i in range(25)]
    corpus = integrity.build_fact_corpus({"noticias": noticias})
    assert "Manchete 24" in corpus
    assert "CORPUS TRUNCADO" not in corpus


@pytest.mark.unit
def test_corpus_do_relatorio_avisa_quando_corta():
    noticias = [{"titulo": f"Manchete {i}", "fonte": "F", "resumo": "x" * 300}
                for i in range(200)]
    corpus = integrity.build_fact_corpus({"noticias": noticias},
                                         teto_corpus=integrity._TETO_CORPUS_RELATORIO)
    assert corpus.endswith("[CORPUS TRUNCADO: incompleto por limite de tamanho]")


def _noticias_de_producao():
    """Tamanho de produção medido em 11/12/2026: 40 itens a ~260 chars (feeds reais)."""
    return [{"titulo": f"Manchete número {i} sobre mercado", "fonte": "Valor Econômico",
             "resumo": "r" * 200} for i in range(40)]


@pytest.mark.unit
def test_modo_relatorio_usa_teto_proprio_e_cabe_a_lista_de_producao():
    """No teto do chat (6.000) só 20 das 40 notícias cabiam e o corpus saía SEMPRE
    truncado — o corretor ficava em "só mexe no que contradiz" todo dia."""
    client = _ClienteEco()
    integrity.validate_and_fix("📰 NOTÍCIAS\n1. *x*", {"noticias": _noticias_de_producao()},
                               client, modo="relatorio")
    corpus = client.calls[0]["messages"][0]["content"]
    assert "Manchete número 39" in corpus
    assert "CORPUS TRUNCADO" not in corpus


@pytest.mark.unit
def test_sem_modo_o_teto_do_chat_continua_o_mesmo():
    """O `reporter` (chat e fallback do `send_report`) não muda: 6.000."""
    corpus = integrity.build_fact_corpus({"noticias": _noticias_de_producao()})
    assert "CORPUS TRUNCADO" in corpus
    assert len(corpus) <= integrity._TETO_CORPUS + 60


@pytest.mark.unit
@pytest.mark.parametrize("texto", [
    "📰 NOTÍCIAS\n1. *Copom mantém Selic* (Valor)",
    "🏛️ POLÍTICA\n1. *LDO aprovada* (Agência Câmara)",
])
def test_modo_relatorio_liga_sem_marcador_de_analise(texto):
    data = {"noticias": [{"titulo": "Copom mantém Selic", "fonte": "Valor"}]}
    client = _ClienteEco()
    out = integrity.validate_and_fix(texto, data, client, modo="relatorio")
    assert len(client.calls) == 1
    assert out == texto


@pytest.mark.unit
def test_modo_relatorio_com_corpus_vazio_nao_chama_o_haiku():
    """Política sem notícia nenhuma: o Sonnet escreve "Nenhuma notícia política
    disponível" e não há contra o que conferir."""
    class _Client:  # nunca deve ser chamado
        pass
    texto = "🏛️ POLÍTICA\nNenhuma notícia política disponível."
    assert integrity.validate_and_fix(texto, {"politica": []}, _Client(),
                                      modo="relatorio") == texto


@pytest.mark.unit
@pytest.mark.parametrize("motivo", ["max_tokens", "refusal"])
def test_saida_cortada_devolve_o_original(motivo):
    """Correção cortada no meio (por limite ou por recusa) passa no piso de 25% e iria
    ao usuário pela metade."""
    class _Cortado:
        def __init__(self):
            self.messages = self

        def create(self, **kwargs):
            r = _Resp("📰 NOTÍCIAS\n1. *Copom mantém Selic* — pela terceira reunião se")
            r.stop_reason = motivo
            return r

    original = "📰 NOTÍCIAS\n1. *Copom mantém Selic* — pela terceira reunião seguida (Valor)"
    data = {"noticias": [{"titulo": "Copom mantém Selic", "fonte": "Valor"}]}
    assert integrity.validate_and_fix(original, data, _Cortado(), modo="relatorio") == original


@pytest.mark.unit
def test_modo_desconhecido_falha_alto():
    with pytest.raises(ValueError):
        integrity.validate_and_fix("x", {"noticias": [{"titulo": "a"}]}, object(),
                                   modo="relatório")
