from __future__ import annotations

import asyncio
import base64
import logging
import re
from datetime import datetime, timezone

from googleapiclient.discovery import build
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import EmailEvent, OAuthToken
from app.inbox import gmail_oauth

log = logging.getLogger(__name__)
# Portal alert senders are noise, not replies. Filtered before any model call.
ALERT_SENDERS = re.compile(r"jobalerts-noreply@linkedin|jobs-noreply@linkedin|messages-noreply@linkedin|"
                           r"noreply@naukri|info@naukri|alerts@shine|noreply@indeed|alert@indeed|"
                           r"no-reply@wellfound|team@hi.wellfound|notifications@", re.I)
QUERY = ("-category:promotions -category:social (subject:(application OR interview OR position OR role OR "
         "opportunity OR candidate OR assessment OR offer OR regret OR \"not moving forward\" OR shortlisted OR "
         "recruiter OR hiring) OR from:(greenhouse.io OR lever.co OR ashbyhq.com OR myworkday.com OR "
         "smartrecruiters.com OR hire.lever.co OR naukri.com OR linkedin.com))")


def _service(creds):
    return build("gmail", "v1", credentials=creds, cache_discovery=False)


def _body(payload) -> str:
    def walk(part):
        if part.get("mimeType", "").startswith("text/plain") and part.get("body", {}).get("data"):
            return base64.urlsafe_b64decode(part["body"]["data"]).decode("utf-8", "ignore")
        for p in part.get("parts", []) or []:
            t = walk(p)
            if t:
                return t
        if part.get("mimeType", "").startswith("text/html") and part.get("body", {}).get("data"):
            html = base64.urlsafe_b64decode(part["body"]["data"]).decode("utf-8", "ignore")
            return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))
        return ""
    return walk(payload)[:4000]


def _fetch_sync(creds, days: int, known_ids: set[str]) -> list[dict]:
    svc = _service(creds)
    res = svc.users().messages().list(userId="me", q=f"newer_than:{days}d {QUERY}", maxResults=100).execute()
    out = []
    for m in res.get("messages", []):
        if m["id"] in known_ids:
            continue
        full = svc.users().messages().get(userId="me", id=m["id"], format="full").execute()
        headers = {h["name"].lower(): h["value"] for h in full.get("payload", {}).get("headers", [])}
        sender = headers.get("from", "")
        if ALERT_SENDERS.search(sender):
            out.append({"id": m["id"], "sender": sender, "subject": headers.get("subject", ""), "body": "",
                        "received_at": _ts(full.get("internalDate")), "alert": True})
            continue
        out.append({"id": m["id"], "sender": sender, "subject": headers.get("subject", ""),
                    "body": _body(full.get("payload", {})), "received_at": _ts(full.get("internalDate")),
                    "alert": False})
    return out


def _ts(ms) -> datetime | None:
    try:
        return datetime.fromtimestamp(int(ms) / 1000, tz=timezone.utc)
    except (TypeError, ValueError):
        return None


def _persist(tok: OAuthToken, creds) -> None:
    if creds.token and creds.expiry:  # refreshed tokens must be persisted
        tok.encrypted = gmail_oauth.creds_to_encrypted(creds)


def _fetch_sent_sync(creds, days: int, known_ids: set[str], limit: int = 150) -> list[dict]:
    """Mail the user sent themselves, newest first, with the headers needed to match it."""
    svc = _service(creds)
    res = svc.users().messages().list(userId="me", q=f"in:sent newer_than:{days}d", maxResults=limit).execute()
    out = []
    for m in res.get("messages", []):
        if m["id"] in known_ids:
            continue
        full = svc.users().messages().get(userId="me", id=m["id"], format="full").execute()
        h = {x["name"].lower(): x["value"] for x in full.get("payload", {}).get("headers", [])}
        out.append({"id": m["id"], "thread_id": full.get("threadId", ""), "to": h.get("to", ""), "cc": h.get("cc", ""),
                    "subject": h.get("subject", ""), "in_reply_to": h.get("in-reply-to", ""), "rfc_id": h.get("message-id", ""),
                    "sent_at": _ts(full.get("internalDate")), "body": _body(full.get("payload", {}))[:1500]})
    return out


async def fetch_sent(tok: OAuthToken, days: int, known_ids: set[str]) -> list[dict]:
    creds = gmail_oauth.creds_from_token(tok.encrypted)
    mails = await asyncio.to_thread(_fetch_sent_sync, creds, days, known_ids)
    _persist(tok, creds)
    return mails


def _replied_sync(creds, my_email: str, addr: str, thread_id: str, days: int) -> bool:
    svc = _service(creds)
    if thread_id:
        t = svc.users().threads().get(userId="me", id=thread_id, format="metadata", metadataHeaders=["From"]).execute()
        for msg in t.get("messages", []):
            frm = next((x["value"] for x in msg.get("payload", {}).get("headers", []) if x["name"].lower() == "from"), "")
            if frm and my_email.lower() not in frm.lower():
                return True
    res = svc.users().messages().list(userId="me", q=f"from:{addr} newer_than:{days}d", maxResults=1).execute()
    return bool(res.get("messages"))


async def recruiter_replied(tok: OAuthToken, my_email: str, addr: str, thread_id: str, days: int) -> bool:
    """True if anyone but us wrote in the thread, or if that address mailed us at all recently."""
    creds = gmail_oauth.creds_from_token(tok.encrypted)
    ok = await asyncio.to_thread(_replied_sync, creds, my_email, addr, thread_id, max(days, 1))
    _persist(tok, creds)
    return ok


async def fetch_recent(db: Session, tok: OAuthToken, days: int = 14) -> list[dict]:
    creds = gmail_oauth.creds_from_token(tok.encrypted)
    known = set(db.scalars(select(EmailEvent.message_id).where(EmailEvent.user_id == tok.user_id)).all())
    mails = await asyncio.to_thread(_fetch_sync, creds, days, known)
    if creds.token and creds.expiry:  # refreshed tokens must be persisted
        tok.encrypted = gmail_oauth.creds_to_encrypted(creds)
    tok.last_sync = datetime.now(timezone.utc)
    return mails
