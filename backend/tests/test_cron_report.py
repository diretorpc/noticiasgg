import os
import pytest
from unittest.mock import patch
from fastapi.testclient import TestClient
from backend.api.main import app

# Arquivo sem nenhuma chamada de rede (medido rodando o arquivo isolado).
# O marcador vale para todos os testes abaixo e coloca este arquivo no
# portao do CI, que roda `pytest backend -m unit`.
pytestmark = pytest.mark.unit

client = TestClient(app)
_SECRET = "test-cron-secret"


def _due(rows, enabled):
    return (
        patch("backend.api.cron_report.schedules.due_now", return_value=rows),
        patch("backend.api.cron_report.schedules.phones_with_engine_enabled", return_value=set(enabled)),
    )


@pytest.mark.unit
def test_cron_report_sem_agendamento_retorna_zero():
    p1, p2 = _due([], [])
    with p1, p2, patch.dict(os.environ, {"CRON_SECRET": _SECRET}):
        r = client.get("/api/cron/report", headers={"x-cron-secret": _SECRET})
    assert r.status_code == 200
    assert r.json()["sent"] == 0


@pytest.mark.unit
def test_cron_report_envia_secoes_agrupadas_por_usuario():
    rows = [
        {"phone": "5534999945010", "section": "commodities"},
        {"phone": "5534999945010", "section": "bolsas"},
    ]
    p1, p2 = _due(rows, ["5534999945010"])
    with p1, p2, \
         patch("backend.api.cron_report.supabase.get_authorized_by_phone",
               return_value={"phone": "5534999945010", "name": "Matheus"}), \
         patch("backend.api.cron_report.report_engine.generate_sections",
               return_value=["MSG-A", "MSG-B"]) as gen, \
         patch("backend.api.cron_report.whatsapp.send_message") as send, \
         patch.dict(os.environ, {"CRON_SECRET": _SECRET}):
        r = client.get("/api/cron/report", headers={"x-cron-secret": _SECRET})
    assert r.status_code == 200
    body = r.json()
    assert body["users"] == 1 and body["sent"] == 1
    called_sections = gen.call_args.args[0]
    assert called_sections == {"commodities": True, "bolsas": True}
    assert send.call_count == 2


@pytest.mark.unit
def test_cron_report_filtra_quem_nao_tem_flag():
    rows = [{"phone": "999", "section": "bolsas"}]
    p1, p2 = _due(rows, [])  # ninguém habilitado
    with p1, p2, \
         patch("backend.api.cron_report.report_engine.generate_sections") as gen, \
         patch("backend.api.cron_report.whatsapp.send_message") as send, \
         patch.dict(os.environ, {"CRON_SECRET": _SECRET}):
        r = client.get("/api/cron/report", headers={"x-cron-secret": _SECRET})
    assert r.json()["users"] == 0
    gen.assert_not_called()
    send.assert_not_called()


@pytest.mark.unit
def test_cron_report_isola_falha_de_usuario():
    rows = [{"phone": "A", "section": "bolsas"}, {"phone": "B", "section": "bolsas"}]
    p1, p2 = _due(rows, ["A", "B"])

    def gen(sections, user, **k):
        if user["phone"] == "A":
            raise RuntimeError("claude down")
        return ["ok"]

    with p1, p2, \
         patch("backend.api.cron_report.supabase.get_authorized_by_phone",
               side_effect=lambda p: {"phone": p, "name": ""}), \
         patch("backend.api.cron_report.report_engine.generate_sections", side_effect=gen), \
         patch("backend.api.cron_report.whatsapp.send_message"), \
         patch.dict(os.environ, {"CRON_SECRET": _SECRET}):
        r = client.get("/api/cron/report", headers={"x-cron-secret": _SECRET})
    body = r.json()
    assert body["sent"] == 1 and body["failed"] == 1


@pytest.mark.unit
def test_cron_report_sem_segredo_401():
    with patch.dict(os.environ, {"CRON_SECRET": _SECRET}):
        r = client.get("/api/cron/report")
    assert r.status_code == 401



def _cron_com_sombra(rodar, envio_falha_para=None):
    rows = [{"phone": "A", "section": "noticias"}, {"phone": "B", "section": "noticias"}]
    p1, p2 = _due(rows, ["A", "B"])
    ordem = []

    def gen(sections, user, sombra=None, **k):
        sombra.append(("noticias", f"texto {user['phone']}", {}))
        return [f"msg {user['phone']}"]

    def envia(p, m):
        if p == envio_falha_para:
            raise RuntimeError("Evolution fora")
        ordem.append(("envio", p))

    with p1, p2, \
         patch("backend.api.cron_report.supabase.get_authorized_by_phone",
               side_effect=lambda p: {"phone": p, "name": ""}), \
         patch("backend.api.cron_report.report_engine.generate_sections", side_effect=gen), \
         patch("backend.api.cron_report.whatsapp.send_message", side_effect=envia), \
         patch("backend.api.cron_report.report_engine.rodar_sombra",
               side_effect=lambda pend, **k: rodar(ordem, pend, **k)), \
         patch.dict(os.environ, {"CRON_SECRET": _SECRET}):
        r = client.get("/api/cron/report", headers={"x-cron-secret": _SECRET})
    return r, ordem


@pytest.mark.unit
def test_cron_report_roda_a_sombra_depois_de_todos_os_envios():
    """A sombra nunca atrasa a entrega de ninguém: roda quando todos já receberam."""
    def rodar(ordem, pend, **k):
        ordem.append(("sombra", len(pend)))
        return len(pend)

    r, ordem = _cron_com_sombra(rodar)
    assert ordem == [("envio", "A"), ("envio", "B"), ("sombra", 2)]
    assert r.json()["sombra"] == 2


@pytest.mark.unit
def test_cron_report_conta_o_prazo_da_sombra_desde_o_inicio():
    """O prazo da sombra conta do INÍCIO da função, não do fim dos envios: contado
    do fim, um cron longo levaria a sombra além dos 300 s da Vercel."""
    from backend.api import cron_report
    relogio = {"t": 1000.0}

    def agora():
        relogio["t"] += 50.0  # cada leitura do relógio = 50 s de envio passados
        return relogio["t"]

    visto = {}

    def rodar(ordem, pend, ate=None, **k):
        visto["ate"] = ate
        return 0

    with patch("backend.api.cron_report.monotonic", side_effect=agora):
        _cron_com_sombra(rodar)
    assert visto["ate"] == 1050.0 + cron_report._PRAZO_SOMBRA


@pytest.mark.unit
def test_prazo_da_sombra_cabe_no_teto_da_funcao():
    import json
    from pathlib import Path
    from backend.api import cron_report
    vercel = json.loads((Path(__file__).resolve().parents[2] / "vercel.json")
                        .read_text(encoding="utf-8"))
    teto = vercel["builds"][0]["config"]["maxDuration"]
    assert cron_report._PRAZO_SOMBRA <= teto - 30  # folga da partida a frio


@pytest.mark.unit
def test_cron_report_sombra_so_leva_o_que_foi_enviado():
    """Texto cujo envio falhou não entra: a tabela diz que `antes` é o ENVIADO."""
    visto = {}

    def rodar(ordem, pend, **k):
        visto["pend"] = pend
        return len(pend)

    r, _ = _cron_com_sombra(rodar, envio_falha_para="A")
    assert [t for _, t, _ in visto["pend"]] == ["texto B"]
    assert r.json()["failed"] == 1


@pytest.mark.unit
def test_cron_report_falha_na_sombra_nao_derruba_o_cron():
    def rodar(ordem, pend, **k):
        raise RuntimeError("supabase fora")

    r, _ = _cron_com_sombra(rodar)
    assert r.status_code == 200
    assert r.json()["sent"] == 2 and r.json()["sombra"] == 0
