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


def test_escala_longa_nao_para_na_curta():
    assert [t for t, _ in cr.numeros("6,2 milhões e 2 millions")] == ["6,2 milhões", "2 millions"]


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


def test_escala_mi():
    assert [v for v, _ in cr.leituras("6,2", "mi")] == pytest.approx([6.2e6])


def test_verdades_apagadas_so_conta_o_que_estava_no_antes():
    antes = "Petróleo cai com a guerra do Irã e a saída de Netanyahu."
    depois = "Petróleo cai com mudanças no mercado de energia e a saída de Netanyahu."
    assert cr.verdades_apagadas(antes, depois, ["guerra do Irã", "Netanyahu", "WASDE"]) == \
        ["guerra do Irã"]
