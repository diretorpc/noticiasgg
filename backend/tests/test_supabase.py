import os
from unittest.mock import patch

import httpx
import pytest

from backend.services import supabase

# Arquivo sem nenhuma chamada de rede (medido rodando o arquivo isolado).
# O marcador vale para todos os testes abaixo e coloca este arquivo no
# portao do CI, que roda `pytest backend -m unit`.
pytestmark = pytest.mark.unit

_ENV = {"SUPABASE_URL": "https://fake.supabase.co", "SUPABASE_KEY": "fake-key"}


def test_client_retenta_apos_timeout_transitorio():
    calls = {"n": 0}

    def fake_handle(self, request):
        calls["n"] += 1
        if calls["n"] == 1:
            raise httpx.ReadTimeout("The read operation timed out")
        return httpx.Response(200, json=[])

    with patch.dict(os.environ, _ENV), \
         patch.object(httpx.HTTPTransport, "handle_request", fake_handle):
        with supabase._client() as c:
            r = c.get("/system_alert_state?rule_id=eq.x&select=last_triggered_at")
    assert r.status_code == 200
    assert calls["n"] == 2


def test_client_retenta_apos_erro_de_conexao():
    calls = {"n": 0}

    def fake_handle(self, request):
        calls["n"] += 1
        if calls["n"] == 1:
            raise httpx.ConnectError("connection refused")
        return httpx.Response(200, json=[])

    with patch.dict(os.environ, _ENV), \
         patch.object(httpx.HTTPTransport, "handle_request", fake_handle):
        with supabase._client() as c:
            r = c.get("/authorized_users?select=phone")
    assert r.status_code == 200
    assert calls["n"] == 2


def test_client_desiste_apos_segunda_falha():
    calls = {"n": 0}

    def fake_handle(self, request):
        calls["n"] += 1
        raise httpx.ReadTimeout("The read operation timed out")

    with patch.dict(os.environ, _ENV), \
         patch.object(httpx.HTTPTransport, "handle_request", fake_handle):
        with supabase._client() as c:
            with pytest.raises(httpx.ReadTimeout):
                c.get("/authorized_users?select=phone")
    assert calls["n"] == 2


def _capture_transport(response_json):
    """Transport fake que grava a request e devolve uma resposta fixa."""
    captured = {}

    def fake_handle(self, request):
        captured["url"] = str(request.url)
        captured["body"] = request.content.decode() if request.content else ""
        return httpx.Response(200, json=response_json)

    return captured, fake_handle


def test_mark_news_sent_persiste_titulo():
    captured, fake_handle = _capture_transport([])
    with patch.dict(os.environ, _ENV), \
         patch.object(httpx.HTTPTransport, "handle_request", fake_handle):
        supabase.mark_news_sent("abc123", title="OPEC+ corta produção")
    assert '"title": "OPEC+ corta produção"' in captured["body"] or \
           '"title":"OPEC+ corta produção"' in captured["body"]


def test_mark_news_sent_sem_titulo_nao_envia_campo():
    captured, fake_handle = _capture_transport([])
    with patch.dict(os.environ, _ENV), \
         patch.object(httpx.HTTPTransport, "handle_request", fake_handle):
        supabase.mark_news_sent("abc123")
    assert "title" not in captured["body"]


def test_get_recent_sent_titles_retorna_lista():
    rows = [{"title": "OPEC+ corta produção"}, {"title": "Fed mantém juros"}]
    captured, fake_handle = _capture_transport(rows)
    with patch.dict(os.environ, _ENV), \
         patch.object(httpx.HTTPTransport, "handle_request", fake_handle):
        titles = supabase.get_recent_sent_titles()
    assert titles == ["OPEC+ corta produção", "Fed mantém juros"]
    assert "title=not.is.null" in captured["url"]
    assert "sent_at=gte." in captured["url"]


def test_get_recent_sent_titles_encoda_cutoff_timestamp():
    """O cutoff ISO termina em '+00:00'. Sem percent-encoding o PostgREST lê o
    '+' como espaço (timestamp inválido) e devolve 400 — dedup degrada sempre.
    A URL precisa encodar o '+' (→ %2B)."""
    captured, fake_handle = _capture_transport([])
    with patch.dict(os.environ, _ENV), \
         patch.object(httpx.HTTPTransport, "handle_request", fake_handle):
        supabase.get_recent_sent_titles()
    assert "+00:00" not in captured["url"]
    assert "%2B" in captured["url"]


def test_delete_history_until_encoda_cutoff_timestamp():
    """Mesma raiz: o cutoff vem do created_at do banco (contém '+00:00'). Sem
    encoding o DELETE vira 400/no-op e o histórico nunca é podado.

    A função mudou de nome em 10/09 (`delete_old_history` apagava por posição,
    o que levava junto mensagens nunca resumidas); a armadilha do encoding é a
    mesma e continua valendo."""
    rows = [{"created_at": "2026-06-24T13:03:56.726574+00:00"}]
    captured, fake_handle = _capture_transport(rows)
    with patch.dict(os.environ, _ENV), \
         patch.object(httpx.HTTPTransport, "handle_request", fake_handle):
        supabase.delete_history_until("553496592975", "2026-06-24T13:03:56.726574+00:00")
    assert "+00:00" not in captured["url"]
    assert "%2B" in captured["url"]


def test_client_nao_retenta_erro_http():
    """4xx/5xx não é falha de transporte — raise_for_status cuida disso nos call sites."""
    calls = {"n": 0}

    def fake_handle(self, request):
        calls["n"] += 1
        return httpx.Response(500, json={"message": "internal"})

    with patch.dict(os.environ, _ENV), \
         patch.object(httpx.HTTPTransport, "handle_request", fake_handle):
        with supabase._client() as c:
            r = c.get("/authorized_users?select=phone")
    assert r.status_code == 500
    assert calls["n"] == 1


def test_count_recent_broadcasts_le_content_range():
    captured = {}

    def fake_handle(self, request):
        captured["url"] = str(request.url)
        captured["prefer"] = request.headers.get("prefer", "")
        return httpx.Response(200, json=[], headers={"content-range": "0-8/9"})

    with patch.dict(os.environ, _ENV), \
         patch.object(httpx.HTTPTransport, "handle_request", fake_handle):
        n = supabase.count_recent_broadcasts()
    assert n == 9
    assert "count=exact" in captured["prefer"]
    assert "title=not.is.null" in captured["url"]
    assert "+00:00" not in captured["url"]  # cutoff encodado (lição do bug fa2b5d0)


def test_get_alert_last_triggered_encoda_rule_id_com_caractere_especial():
    """A4: `rule_id` hoje chega normalizado por `_source_rule_id`, mas isto protege
    qualquer chamador futuro que esqueça — um rule_id com '&' cru cortaria a query
    string do PostgREST e o filtro viraria outra coisa em silêncio."""
    captured, fake_handle = _capture_transport([])
    with patch.dict(os.environ, _ENV), \
         patch.object(httpx.HTTPTransport, "handle_request", fake_handle):
        supabase.get_alert_last_triggered("news_source_s&p_global")
    assert "rule_id=eq.news_source_s%26p_global" in captured["url"]
    # o '&' cru não pode sobrar separando outro parâmetro
    assert "rule_id=eq.news_source_s&p_global" not in captured["url"]


def test_count_recent_broadcasts_zero_quando_sem_header():
    def fake_handle(self, request):
        return httpx.Response(200, json=[])

    with patch.dict(os.environ, _ENV), \
         patch.object(httpx.HTTPTransport, "handle_request", fake_handle):
        n = supabase.count_recent_broadcasts()
    assert n == 0


def test_get_config_row_devolve_linha_completa():
    row = {"key": "soja_fretes", "value": {"pontal": 9.0}, "updated_at": "2026-09-01T00:00:00+00:00",
           "updated_by": "x@y.com"}
    captured, fake_handle = _capture_transport([row])
    with patch.dict(os.environ, _ENV), \
         patch.object(httpx.HTTPTransport, "handle_request", fake_handle):
        out = supabase.get_config_row("soja_fretes")
    assert out == row
    assert "key=eq.soja_fretes" in captured["url"]
    assert "select=key%2Cvalue%2Cupdated_at%2Cupdated_by" in captured["url"] or \
           "select=key,value,updated_at,updated_by" in captured["url"]


def test_get_config_row_none_quando_nao_existe():
    captured, fake_handle = _capture_transport([])
    with patch.dict(os.environ, _ENV), \
         patch.object(httpx.HTTPTransport, "handle_request", fake_handle):
        out = supabase.get_config_row("nao_existe")
    assert out is None


def test_upsert_config_envia_updated_at():
    captured, fake_handle = _capture_transport([])
    with patch.dict(os.environ, _ENV), \
         patch.object(httpx.HTTPTransport, "handle_request", fake_handle):
        supabase.upsert_config("soja_fretes", {"pontal": 9.0})
    assert '"updated_at"' in captured["body"]


def test_upsert_config_envia_updated_by_quando_informado():
    captured, fake_handle = _capture_transport([])
    with patch.dict(os.environ, _ENV), \
         patch.object(httpx.HTTPTransport, "handle_request", fake_handle):
        supabase.upsert_config("soja_fretes", {"pontal": 9.0}, updated_by="matheusmouro@hotmail.com")
    assert '"updated_by": "matheusmouro@hotmail.com"' in captured["body"] or \
           '"updated_by":"matheusmouro@hotmail.com"' in captured["body"]


def test_upsert_config_sem_updated_by_continua_funcionando():
    """Chamadores existentes (report_prompts) não passam updated_by."""
    captured, fake_handle = _capture_transport([])
    with patch.dict(os.environ, _ENV), \
         patch.object(httpx.HTTPTransport, "handle_request", fake_handle):
        supabase.upsert_config("report_prompt_bolsas", "PROMPT")
    assert '"key": "report_prompt_bolsas"' in captured["body"] or \
           '"key":"report_prompt_bolsas"' in captured["body"]


def test_upsert_config_sem_updated_by_nao_manda_o_campo():
    """Achado 9: mandar `"updated_by": null` sobrescreveria, no upsert (merge-
    duplicates), o e-mail já gravado pelo painel numa edição anterior. Omitir
    o campo por completo faz o PostgREST preservar o valor existente na linha."""
    captured, fake_handle = _capture_transport([])
    with patch.dict(os.environ, _ENV), \
         patch.object(httpx.HTTPTransport, "handle_request", fake_handle):
        supabase.upsert_config("soja_fretes", {"pontal": 9.0})
    assert "updated_by" not in captured["body"]


def test_log_corretor_sombra_manda_so_os_campos_da_tabela():
    """Chave fora do contrato faz o PostgREST devolver 400 e a linha se perde inteira."""
    captured, fake_handle = _capture_transport([{"id": 1}])
    with patch.dict(os.environ, _ENV), \
         patch.object(httpx.HTTPTransport, "handle_request", fake_handle):
        ok = supabase.log_corretor_sombra({"secao": "noticias", "antes": "a", "depois": "a",
                                           "intruso": "x"})
    assert ok is True
    assert captured["url"].endswith("/corretor_sombra")
    assert '"intruso"' not in captured["body"] and '"secao"' in captured["body"]


def test_log_corretor_sombra_engole_falha():
    """Roda depois que o relatório já foi enviado: falhar aqui não pode quebrar o cron."""
    def falha(self, request):
        return httpx.Response(404, json={"message": "relation corretor_sombra does not exist"})

    with patch.dict(os.environ, _ENV), patch.object(httpx.HTTPTransport, "handle_request", falha):
        assert supabase.log_corretor_sombra({"secao": "noticias", "antes": "a",
                                             "depois": "a"}) is False


def test_log_corretor_sombra_sem_dados_quando_eles_nao_viram_json():
    """NaN (ou outro valor que o JSON estrito recusa) nos dados não pode levar junto o
    antes/depois, que é o que a medição precisa."""
    captured, fake_handle = _capture_transport([{"id": 1}])
    with patch.dict(os.environ, _ENV), \
         patch.object(httpx.HTTPTransport, "handle_request", fake_handle):
        ok = supabase.log_corretor_sombra({"secao": "analise", "antes": "a", "depois": "b",
                                           "dados": {"x": float("nan")}})
    assert ok is True
    assert '"dados"' not in captured["body"] and '"antes"' in captured["body"]


def test_log_corretor_sombra_nao_repete_quando_a_rede_cai():
    """Timeout de rede: repetir sem os dados dobraria o tempo que o prazo do cron
    reserva para a gravação."""
    chamadas = {"n": 0}

    def cai(self, request):
        chamadas["n"] += 1
        raise httpx.ReadTimeout("timed out")

    with patch.dict(os.environ, _ENV), patch.object(httpx.HTTPTransport, "handle_request", cai), \
         patch("backend.services.supabase.time.sleep"):
        assert supabase.log_corretor_sombra({"secao": "a", "antes": "a", "depois": "a",
                                             "dados": {"x": 1}}) is False
    assert chamadas["n"] == 2  # a tentativa do transporte, e nenhuma a mais


def test_log_corretor_sombra_nao_repete_em_erro_do_servidor():
    """503 não é culpa dos dados: repetir sem eles gravaria `dados` NULL à toa e
    estouraria o tempo que o prazo do cron reserva."""
    chamadas = {"n": 0}

    def fora(self, request):
        chamadas["n"] += 1
        return httpx.Response(503, json={"message": "indisponível"})

    with patch.dict(os.environ, _ENV), patch.object(httpx.HTTPTransport, "handle_request", fora):
        assert supabase.log_corretor_sombra({"secao": "a", "antes": "a", "depois": "a",
                                             "dados": {"x": 1}}) is False
    assert chamadas["n"] == 1


def test_log_corretor_sombra_repete_sem_dados_quando_o_postgres_recusa():
    """400 do PostgREST (um \\u0000 num resumo de RSS, por ex.) é culpa do conteúdo."""
    corpos = []

    def recusa_dados(self, request):
        corpo = request.content.decode()
        corpos.append(corpo)
        if '"dados"' in corpo:
            return httpx.Response(400, json={"message": "unsupported Unicode escape"})
        return httpx.Response(201, json=[{"id": 1}])

    with patch.dict(os.environ, _ENV), \
         patch.object(httpx.HTTPTransport, "handle_request", recusa_dados):
        assert supabase.log_corretor_sombra({"secao": "a", "antes": "a", "depois": "a",
                                             "dados": {"x": "\\u0000"}}) is True
    assert len(corpos) == 2 and '"dados"' not in corpos[1]
