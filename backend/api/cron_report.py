import logging
from time import monotonic
from datetime import datetime, timezone, timedelta

from fastapi import APIRouter, Request

from backend.api.cron_auth import check_cron_secret
from backend.services import report_engine, whatsapp, supabase, schedules

logger = logging.getLogger("noticiasgg")
router = APIRouter()

_BRT = timezone(timedelta(hours=-3))
# `maxDuration` da função é 300 s (vercel.json); a folga cobre a partida a frio e a
# resposta. Só o modo sombra respeita este prazo: os envios vêm antes dele.
_PRAZO_SOMBRA = 270.0


@router.get("/api/cron/report")
async def cron_report(request: Request):
    check_cron_secret(request)
    inicio = monotonic()

    now = datetime.now(_BRT)
    weekday, hour = now.weekday(), now.hour

    rows = schedules.due_now(weekday, hour)
    enabled = schedules.phones_with_engine_enabled()

    by_phone: dict[str, list[str]] = {}
    for r in rows:
        if r["phone"] in enabled:
            by_phone.setdefault(r["phone"], []).append(r["section"])

    sent = failed = 0
    pedidas = geradas = 0
    sombra: list = []
    for phone, sections in by_phone.items():
        pedidas += len(sections)
        try:
            user = supabase.get_authorized_by_phone(phone) or {"phone": phone, "name": ""}
            # Lista do usuário: só entra na sombra o que foi de fato ENVIADO.
            sombra_do_usuario: list = []
            messages = report_engine.generate_sections({s: True for s in sections}, user,
                                                       sombra=sombra_do_usuario)
            if not messages:
                # generate_sections engole a falha de cada secao; lista vazia
                # significa que NENHUMA foi gerada. Contar isso como envio fazia
                # o cron reportar sucesso numa manha em que ninguem recebeu nada.
                raise RuntimeError(f"nenhuma das {len(sections)} secoes foi gerada")
            for msg in messages:
                whatsapp.send_message(phone, msg)
            sombra.extend(sombra_do_usuario)
            geradas += len(messages)
            if len(messages) < len(sections):
                # Numero no corpo do JSON da invocacao nao chega a ninguem;
                # o log e o que o boletim de saude e a Vercel mostram.
                logger.warning("cron_report: envio parcial para %s - %d de %d secoes",
                               phone, len(messages), len(sections))
            sent += 1
        except Exception:
            logger.exception("cron_report falhou para %s", phone)
            failed += 1

    # Modo sombra do corretor DEPOIS de todos os envios: nunca atrasa a entrega de
    # ninguém, e nada do que roda aqui chega ao WhatsApp.
    sombra_gravadas = 0
    try:
        sombra_gravadas = report_engine.rodar_sombra(sombra, ate=inicio + _PRAZO_SOMBRA)
    except Exception:
        logger.exception("cron_report: modo sombra falhou")

    return {"status": "ok", "weekday": weekday, "hour": hour,
            "users": len(by_phone), "sent": sent, "failed": failed,
            "sections_requested": pedidas, "sections_generated": geradas,
            "sombra": sombra_gravadas}
