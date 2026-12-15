from datetime import date, datetime, timedelta, timezone
from unittest.mock import patch

import pytest

from backend.services import alert_checker
from backend.services.alert_rules import COPOM_DATES

pytestmark = pytest.mark.unit

# Calendário oficial divulgado pelo BCB (decisão sai no 2º dia, sempre quarta).
# 2027: comunicado de jun/2026, conferido em 15/12/2026 via InfoMoney (Estadão).
_OFICIAL = {
    2026: {
        "2026-01-28", "2026-03-18", "2026-04-29", "2026-06-17",
        "2026-08-05", "2026-09-16", "2026-11-04", "2026-12-09",
    },
    2027: {
        "2027-01-27", "2027-03-17", "2027-04-28", "2027-06-16",
        "2027-08-04", "2027-09-22", "2027-10-27", "2027-12-08",
    },
}


def _do_ano(ano: int) -> set[str]:
    return {d for d in COPOM_DATES if d.startswith(f"{ano}-")}


@pytest.mark.unit
@pytest.mark.parametrize("ano", sorted(_OFICIAL))
def test_copom_tem_oito_reunioes_todas_na_quarta(ano):
    """Copom decide sempre na quarta. Pega de graça o erro de 2026: as 8 datas
    eram quintas (calendário de 2025 rotulado como 2026)."""
    datas = _do_ano(ano)
    assert len(datas) == 8
    for d in datas:
        assert date.fromisoformat(d).weekday() == 2, f"{d} não é quarta-feira"


@pytest.mark.unit
@pytest.mark.parametrize("ano", sorted(_OFICIAL))
def test_copom_bate_com_calendario_oficial(ano):
    assert _do_ano(ano) == _OFICIAL[ano]


@pytest.mark.unit
def test_calendario_copom_so_tem_anos_conferidos():
    """Data de um ano sem oráculo acima entraria sem ninguém conferir."""
    assert {int(d[:4]) for d in COPOM_DATES} == set(_OFICIAL)


@pytest.mark.unit
def test_calendario_copom_cobre_o_ano_corrente():
    """Catraca: num ano sem datas o alerta morre calado (nenhuma data casa, zero
    log). Este teste quebra o CI em janeiro para obrigar a atualização anual."""
    assert _do_ano(date.today().year), (
        f"calendário do Copom sem datas de {date.today().year}: atualizar alert_rules.py")


class _Relogio(datetime):
    """Relógio parado num INSTANTE (UTC) e convertido para o fuso que o código
    pedir. Devolver "10:00 no fuso pedido" (versão anterior) deixava os testes
    verdes mesmo com `_BRT` trocado por UTC (mutação do Apolo, 15/12/2026)."""
    instante = datetime.fromisoformat("2027-01-27T13:00:00+00:00")

    @classmethod
    def now(cls, tz=None):
        # Sem fuso, `astimezone(None)` usaria o da MÁQUINA: verde em BRT, vermelho
        # no CI (UTC). Melhor reprovar aqui, igual em qualquer máquina.
        assert tz is not None, "alert_checker chamou datetime.now() sem fuso"
        return cls.instante.astimezone(tz)


_BRT_GABARITO = timezone(timedelta(hours=-3))  # não usar alert_checker._BRT como gabarito


def _em(utc: str):
    _Relogio.instante = datetime.fromisoformat(utc)
    return patch.object(alert_checker, "datetime", _Relogio)


@pytest.mark.unit
def test_alerta_copom_dispara_na_primeira_reuniao_de_2027():
    """O que importa é o alerta, não a lista: em 27/01/2027 ele tem que sair."""
    with _em("2027-01-27T13:00:00+00:00"), \
         patch.object(alert_checker, "_cooldown_ok", return_value=True), \
         patch.object(alert_checker, "_broadcast", return_value=1) as broadcast, \
         patch.object(alert_checker.supabase, "set_alert_triggered") as marca:
        assert alert_checker._check_copom([{"phone": "x"}]) == 1
    broadcast.assert_called_once()
    marca.assert_called_once_with("copom_2027-01-27")


@pytest.mark.unit
@pytest.mark.parametrize("utc, brt", [
    ("2027-01-27T00:30:00+00:00", "26/01 21:30, véspera (em UTC+9 já seria dia 27)"),
    ("2027-01-27T03:00:00+00:00", "27/01 00:00, madrugada"),
    ("2027-01-27T09:30:00+00:00", "27/01 06:30, antes das 7h (em UTC já seriam 9:30)"),
    ("2027-01-27T21:30:00+00:00", "27/01 18:30, decisão saindo"),
    ("2027-01-27T23:15:00+00:00", "27/01 20:15, decisão já anunciada"),
])
def test_alerta_copom_fica_quieto_fora_da_janela(utc, brt):
    with _em(utc), \
         patch.object(alert_checker, "_cooldown_ok", return_value=True), \
         patch.object(alert_checker, "_broadcast", return_value=1) as broadcast, \
         patch.object(alert_checker.supabase, "set_alert_triggered"):
        assert alert_checker._check_copom([{"phone": "x"}]) == 0, brt
    broadcast.assert_not_called()


@pytest.mark.unit
@pytest.mark.parametrize("utc", [
    "2027-01-26T13:00:00+00:00",  # 26/01 10:00 BRT, véspera
    "2027-01-28T13:00:00+00:00",  # 28/01 10:00 BRT, dia seguinte
])
def test_dia_sem_reuniao_dentro_da_janela_fica_quieto(utc):
    """Barrado pela DATA, não pela hora: sem este caso, apagar o filtro de data
    mandava "Reunião do COPOM hoje" todo dia às 07:00 com a suíte verde
    (2ª revisão do Apolo, 15/12/2026)."""
    with _em(utc), \
         patch.object(alert_checker, "_cooldown_ok", return_value=True), \
         patch.object(alert_checker, "_broadcast", return_value=1) as broadcast, \
         patch.object(alert_checker.supabase, "set_alert_triggered"):
        assert alert_checker._check_copom([{"phone": "x"}]) == 0
    broadcast.assert_not_called()


@pytest.mark.unit
def test_alerta_copom_dentro_da_janela_em_brt_e_nao_em_utc():
    """17:30 BRT = 20:30 UTC: dentro da janela só se o código usa BRT."""
    with _em("2027-01-27T20:30:00+00:00"), \
         patch.object(alert_checker, "_cooldown_ok", return_value=True), \
         patch.object(alert_checker, "_broadcast", return_value=1), \
         patch.object(alert_checker.supabase, "set_alert_triggered"):
        assert alert_checker._check_copom([{"phone": "x"}]) == 1


@pytest.mark.unit
def test_dia_de_reuniao_inteiro_no_cron_sai_uma_vez_so():
    """O cron roda a cada 15 min. Antes, com só o cooldown de 20 h, saía à
    00:00 e de novo às 20:15, com a decisão já anunciada: em produção, o
    último envio gravado das reuniões de 16/09, 04/11 e 09/12/2026 foi às
    20:15 BRT. Estado do cooldown em memória, relógio andando de verdade."""
    estado: dict[str, datetime] = {}
    envios: list[datetime] = []

    def _broadcast(msg, recipients, errors=None):
        envios.append(_Relogio.instante)
        return 1

    def _marca(rule_id):
        estado[rule_id] = _Relogio.instante

    inicio = datetime.fromisoformat("2027-01-27T03:00:00+00:00")  # 27/01 00:00 BRT
    with patch.object(alert_checker, "datetime", _Relogio), \
         patch.object(alert_checker.supabase, "get_alert_last_triggered",
                      side_effect=lambda rid: estado.get(rid)), \
         patch.object(alert_checker.supabase, "set_alert_triggered", side_effect=_marca), \
         patch.object(alert_checker, "_broadcast", side_effect=_broadcast):
        for passo in range(24 * 4 + 4):  # o dia inteiro e mais 1 h
            _Relogio.instante = inicio + timedelta(minutes=15 * passo)
            alert_checker._check_copom([{"phone": "x"}])

    assert [e.astimezone(_BRT_GABARITO).strftime("%d/%m %H:%M") for e in envios] == \
        ["27/01 07:00"]


@pytest.mark.unit
def test_whatsapp_fora_de_manha_reenvia_a_tarde_uma_vez():
    """Só marca a reunião como avisada quando alguém RECEBEU: com o WhatsApp
    fora até 15:30, o aviso sai às 15:30, uma vez. Marcar com 0 entregues
    perdia o dia inteiro calado (2ª revisão do Apolo, 15/12/2026)."""
    estado: dict[str, datetime] = {}
    envios: list[datetime] = []
    volta = datetime.fromisoformat("2027-01-27T18:30:00+00:00")  # 15:30 BRT

    def _broadcast(msg, recipients, errors=None):
        if _Relogio.instante < volta:
            return 0
        envios.append(_Relogio.instante)
        return 1

    inicio = datetime.fromisoformat("2027-01-27T03:00:00+00:00")  # 27/01 00:00 BRT
    with patch.object(alert_checker, "datetime", _Relogio), \
         patch.object(alert_checker.supabase, "get_alert_last_triggered",
                      side_effect=lambda rid: estado.get(rid)), \
         patch.object(alert_checker.supabase, "set_alert_triggered",
                      side_effect=lambda rid: estado.__setitem__(rid, _Relogio.instante)), \
         patch.object(alert_checker, "_broadcast", side_effect=_broadcast):
        for passo in range(24 * 4):
            _Relogio.instante = inicio + timedelta(minutes=15 * passo)
            alert_checker._check_copom([{"phone": "x"}])
    assert envios == [volta]
