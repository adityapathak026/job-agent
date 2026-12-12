"""Match a classified mail to a tracked application and move its status forward.
Company first, then title; never guess. Unmatched mails stay visible in the dashboard."""

from __future__ import annotations

import re
from urllib.parse import urlsplit

from sqlalchemy.orm import Session

from app.core.identity import norm_text
from app.db.models import Application, EmailEvent

BUCKET_STATUS = {"rejection": "rejected", "interview": "interviewing", "screening": "screening", "offer": "offer"}


def _domain(sender: str) -> str:
    m = re.search(r"@([\w.-]+)", sender)
    return m.group(1).lower() if m else ""


def find_match(ev: EmailEvent, apps: list[Application]) -> Application | None:
    if ev.application_id:
        return next((a for a in apps if a.id == ev.application_id), None)
    dom = _domain(ev.sender)
    text = norm_text(f"{ev.subject} {ev.summary}")
    for a in apps:
        comp = norm_text(a.posting.company)
        if not comp:
            continue
        head = comp.split()[0]
        if len(head) >= 4 and head in dom:
            return a
    for a in apps:
        comp = norm_text(a.posting.company)
        if comp and len(comp) >= 4 and comp in text:
            return a
    return None


def apply_update(db: Session, ev: EmailEvent, apps: list[Application]) -> Application | None:
    status = BUCKET_STATUS.get(ev.bucket)
    if not status:
        return None
    app = find_match(ev, apps)
    if not app:
        return None
    ev.application_id = app.id
    note = f"mail {ev.received_at.date() if ev.received_at else ''}: {ev.summary or ev.subject}"[:200]
    app.move(status, note)
    return app
