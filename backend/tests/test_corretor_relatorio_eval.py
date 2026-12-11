"""O juiz da medição do corretor é código: se ele ler número errado, a conclusão
"o corretor não apaga dado certo" sai errada sem ninguém ver."""
import json

import pytest

from backend.evals import corretor_relatorio as cr

pytestmark = pytest.mark.unit


@pytest.mark.parametrize("token,escala,esperado", [
    ("5,17", None, {5.17}),
    ("168.277,55", None, {168277.55}),
    ("168277.55", None, {168277.55}),
    ("13,75", None, {13.75}),
    ("1.234", None, {1234.0, 1.234}),
    ("64", "mil", {64000.0}),
    ("6,2", "milhões", {6.2e6}),
])
def test_leituras(token, escala, esperado):
    assert sorted(v for v, _ in cr.leituras(token, escala)) == pytest.approx(sorted(esperado))


@pytest.mark.parametrize("citado,dado", [
    ("6,2 milhões", "6.2 million"),
    ("1,5 bilhão", "$1.5 billion"),
    ("1,5 bi", "$1.5bn"),
    ("64 mil", "64 thousand"),
    ("1,3%", '"variacao_pct": -1.27'),
    ("0,4%", "rises 0.36% in November"),
    ("64 mil", "64.400 toneladas"),
])
def test_ancora_em_ingles_e_arredondado(citado, dado):
    """Metade das notícias vem em inglês, e o Sonnet arredonda: sem isto, dado certo
    apagado caía em "sem âncora" e a medição dizia 0 quando não era (achado 1 do
    Apolo, 2ª passada, 11/12/2026)."""
    dados = [v for _, v in cr.numeros(dado)]
    assert cr.ancorado(cr.numeros(citado)[0][1], dados)


@pytest.mark.parametrize("citado,dado", [
    ("2,3%", "escala 6x1 em 2 etapas"),
    ("2027", "2 thousand barrels"),
    ("2026", "up 2k"),
    ("700 pontos", "1 thousand"),
])
def test_dado_impreciso_nao_ancora_numero_mais_preciso(citado, dado):
    """A folga é a do número CITADO. Com a folga do dado, um "2" solto no corpus (±0,5)
    ancorava "2,3%" inventado, e o juiz contava como "apagou dado certo" o acerto do
    corretor: 76 de 99 decimais inventados "ancorados" nas notícias reais (achado do
    Apolo, 3ª passada, 11/12/2026)."""
    dados = [v for _, v in cr.numeros(dado)]
    assert not cr.ancorado(cr.numeros(citado)[0][1], dados)


def test_escala_por_extenso_entra_no_numero():
    assert [t for t, _ in cr.numeros("6,2 milhões e 2 millions")] == ["6,2 milhões", "2 millions"]


@pytest.mark.parametrize("texto,valor", [
    ("5 milho", 5.0), ("2 bitcoins", 2.0), ("3 trigo", 3.0), ("5 km", 5.0),
])
def test_escala_so_entra_como_palavra_inteira(texto, valor):
    (_, v), = cr.numeros(texto)
    assert {x for x, _ in v} == {valor}


def test_numeros_ignora_numeracao_de_lista_e_nome_com_digito():
    texto = "1. *Lula no G7*\n2) Selic em 13,75% e S&P 500 a R$5,17"
    assert [t for t, _ in cr.numeros(texto)] == ["13,75", "500", "5,17"]


def test_removidos_e_ancorado():
    dados = [v for _, v in cr.numeros(json.dumps(
        {"resumo": "somaram 6,2 milhões de toneladas", "preco": 168277.55}, ensure_ascii=False))]
    antes = "IBOV a 168,3 mil pontos; China comprou 6,2 milhões de t e o café subiu 47,3%."
    depois = "IBOV a 168,3 mil pontos."
    tirados = cr.removidos(antes, depois)
    assert [t for t, _ in tirados] == ["6,2 milhões", "47,3"]
    assert [cr.ancorado(v, dados) for _, v in tirados] == [True, False]
    # arredondado ("168,3 mil" do 168.277,55) conta como ancorado, não como invenção
    assert cr.ancorado(cr.numeros("168,3 mil")[0][1], dados)


def test_inteiro_nao_ganha_folga():
    """Com 0,5% de folga, "2027" inventado batia com o "2026" de uma data dos dados."""
    dados = [v for _, v in cr.numeros("publicado em 2026")]
    assert not cr.ancorado(cr.numeros("adiadas para 2027")[0][1], dados)
    assert cr.ancorado(cr.numeros("aos 168.277 pts")[0][1],
                       [v for _, v in cr.numeros('"preco": 168277.55')])


def test_removidos_conta_repeticao():
    assert [t for t, _ in cr.removidos("2027 e 2027", "só 2027")] == ["2027"]
    assert [t for t, _ in cr.removidos("de 2025 para 2027", "em 2025")] == ["2027"]


def test_removidos_casa_o_igual_antes_do_arredondado():
    """Guloso, o "3,1" casava com o "3" que ficou, e o juiz dizia que o apagado era o
    "3" — trocando ancorado por sem âncora conforme o caso."""
    assert [t for t, _ in cr.removidos("inflação a 3,1% e alta de 3 pontos",
                                       "alta de 3 pontos")] == ["3,1"]


def test_arredondar_nao_conta_como_apagar():
    """O 2º passe olha nos dois sentidos: a folga é a do número MENOS preciso, que
    aqui é o do depois. Sem isto, arredondar virava "apagou dado certo"."""
    assert cr.removidos("IBOV caiu 1,27% e o dólar subiu 0,36%",
                        "IBOV caiu 1,3% e o dólar subiu 0,4%") == []


def test_medir_para_antes_de_pagar_quando_um_corpus_vem_vazio(tmp_path, monkeypatch):
    """Corpus vazio numa seção que não é a primeira: as anteriores já teriam sido
    pagas e nada gravado. A checagem vem antes de qualquer chamada."""
    from backend.services import integrity, report_engine

    def _nao_chame(*a, **k):
        raise AssertionError("pagou antes de checar o corpus")

    vazio = tmp_path / "noticias.json"
    vazio.write_text("[]", encoding="utf-8")
    monkeypatch.setattr(report_engine, "_render", _nao_chame)
    monkeypatch.setattr(cr, "Anthropic", _nao_chame)
    validador, ligado = integrity.validate_and_fix, report_engine._corretor_ligado
    with pytest.raises(RuntimeError, match="corpus vazio em noticias"):
        cr.medir(1, False, ["analise", "noticias"], noticias=vazio)
    assert integrity.validate_and_fix is validador
    assert report_engine._corretor_ligado is ligado


def test_escala_mi():
    assert [v for v, _ in cr.leituras("6,2", "mi")] == pytest.approx([6.2e6])


def test_verdades_apagadas_so_conta_o_que_estava_no_antes():
    antes = "Petróleo cai com a guerra do Irã e a saída de Netanyahu."
    depois = "Petróleo cai com mudanças no mercado de energia e a saída de Netanyahu."
    assert cr.verdades_apagadas(antes, depois, ["guerra do Irã", "Netanyahu", "WASDE"]) == \
        ["guerra do Irã"]
