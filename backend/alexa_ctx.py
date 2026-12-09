"""Per-request Alexa context (device capabilities + Reminders API access) shared
between the Alexa webhook and the assistant tools that run in its worker thread.

The webhook puts a dict here with set(); a worker thread started for that
request calls set() with the same dict, so a tool (remind_me) can reach the
device's Reminders API and tell the webhook if permission is missing."""
from __future__ import annotations

import logging
import threading
from datetime import datetime, timezone

import requests

logger = logging.getLogger(__name__)

_local = threading.local()
REMINDER_PERMISSION = "alexa::alerts:reminders:skill:readwrite"


def set(ctx):          # noqa: A001 (shadowing builtin is deliberate and local)
    _local.ctx = ctx


def get():
    return getattr(_local, "ctx", None)


# Office location recorded for every check-in/out made by voice (owner, 2026-12-09)
DEFAULT_LOCATION = (19.099910187831483, 72.91663062883585)


def create_reminder(text: str, when_ist: str, locale: str = "en-IN") -> str:
    """Put a spoken reminder on the Echo that is being talked to.
    when_ist is 'YYYY-MM-DD HH:MM' (IST). Returns 'ok' | 'denied' | 'unavailable'.
    Never raises."""
    ctx = get()
    if not ctx or not ctx.get("api_endpoint") or not ctx.get("api_token"):
        return "unavailable"
    try:
        body = {
            "requestTime": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000"),
            "trigger": {"type": "SCHEDULED_ABSOLUTE",
                        "scheduledTime": when_ist[:10] + "T" + when_ist[11:16] + ":00",
                        "timeZoneId": "Asia/Kolkata"},
            "alertInfo": {"spokenInfo": {"content": [{"locale": locale, "text": str(text)[:200]}]}},
            "pushNotification": {"status": "ENABLED"},
        }
        r = requests.post(ctx["api_endpoint"].rstrip("/") + "/v1/alerts/reminders",
                          json=body, timeout=5,
                          headers={"Authorization": "Bearer " + ctx["api_token"]})
        if r.status_code in (200, 201):
            return "ok"
        if r.status_code in (401, 403):
            ctx["need_reminder_permission"] = True
            return "denied"
        logger.warning("alexa reminders: HTTP %s %s", r.status_code, r.text[:200])
    except Exception:
        logger.exception("alexa reminders failed")
    return "unavailable"
