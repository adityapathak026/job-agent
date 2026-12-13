"""Interview slots from mail into Google Calendar. Extraction is model-based with a
confidence floor; the event is created only when the user granted the calendar scope.
Without it the slot is still recorded and shown on the dashboard."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone

from app.inbox import gmail_oauth
from app.llm import prompts, router

log = logging.getLogger(__name__)
CAL_SCOPE = "https://www.googleapis.com/auth/calendar.events"


def parse_iso(s: str) -> datetime | None:
    try:
        d = datetime.fromisoformat((s or "").replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone(timedelta(hours=5, minutes=30)))
    except ValueError:
        return None


async def extract_slot(sender: str, subject: str, body: str, received_at: datetime | None) -> dict | None:
    try:
        res = await router.complete(prompts.load("slot_extract").format(
            today=datetime.now().date().isoformat(), received=(received_at or datetime.now()).isoformat(timespec="minutes"),
            sender=sender, subject=subject, body=(body or "")[:3000]), want_json=True, max_tokens=250, temperature=0.0)
    except router.LLMUnavailable as e:
        log.warning("slot extraction degraded: %s", e)
        return None
    d = res.data if isinstance(res.data, dict) else {}
    if not d.get("found") or float(d.get("confidence") or 0) < 0.7:
        return None
    start = parse_iso(str(d.get("start") or ""))
    if not start or start < datetime.now(timezone.utc) - timedelta(hours=1):
        return None
    end = parse_iso(str(d.get("end") or "")) or start + timedelta(minutes=45)
    return {"start": start.isoformat(), "end": end.isoformat(), "timezone": d.get("timezone") or "",
            "location": str(d.get("location") or ""), "meeting_link": str(d.get("meeting_link") or ""),
            "confidence": float(d.get("confidence") or 0)}


def can_calendar(tok) -> bool:
    try:
        import json
        return CAL_SCOPE in (json.loads(gmail_oauth.decrypt(tok.encrypted)).get("scopes") or [])
    except Exception:
        return False


def _insert_sync(creds, summary: str, description: str, slot: dict) -> str:
    from googleapiclient.discovery import build
    svc = build("calendar", "v3", credentials=creds, cache_discovery=False)
    body = {"summary": summary, "description": description, "location": slot.get("meeting_link") or slot.get("location") or "",
            "start": {"dateTime": slot["start"]}, "end": {"dateTime": slot["end"]},
            "reminders": {"useDefault": False, "overrides": [{"method": "popup", "minutes": 60}, {"method": "email", "minutes": 24 * 60}]}}
    ev = svc.events().insert(calendarId="primary", body=body).execute()
    return ev.get("id", "")


async def create_event(tok, summary: str, description: str, slot: dict) -> str:
    creds = gmail_oauth.creds_from_token(tok.encrypted)
    eid = await asyncio.to_thread(_insert_sync, creds, summary, description, slot)
    if creds.token and creds.expiry:
        tok.encrypted = gmail_oauth.creds_to_encrypted(creds)
    return eid
