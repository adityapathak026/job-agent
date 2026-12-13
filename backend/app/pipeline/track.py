"""Outcome tracking: the feedback half of the loop. Without it an application whose
status never leaves `applied` is indistinguishable from a dead posting."""

from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.browser import humanize
from app.core.identity import canon_url, role_key
from app.core.profile_schema import Profile
from app.db.models import LIVE_STATUSES, Application, OAuthToken, PortalSession, Posting
from app.inbox import calendar as cal, classify, gmail_client, match
from app.portals.registry import ADAPTERS

log = logging.getLogger(__name__)
STATUS_WORDS = (("rejected", r"not selected|rejected|no longer accepting|unsuccessful"),
                ("screening", r"shortlisted|resume downloaded|application viewed|viewed by employer"),
                ("interviewing", r"interview"), ("offer", r"hired|offer"))


async def triage_inbox(db: Session, user_id: int, rlog) -> dict:
    tok = db.scalar(select(OAuthToken).where(OAuthToken.user_id == user_id, OAuthToken.provider == "gmail"))
    if not tok:
        rlog("inbox: Gmail not connected — statuses not refreshed from mail")
        return {"connected": False}
    apps = db.scalars(select(Application).join(Posting).where(
        Application.user_id == user_id, Application.status.in_(LIVE_STATUSES + ("incomplete",)))).all()
    if not apps:
        return {"connected": True, "tracked": 0}
    mails = await gmail_client.fetch_recent(db, tok, days=14)
    counts: dict = {"connected": True, "mails": len(mails), "updated": 0, "unmatched": 0, "needs_reply": 0, "interviews_scheduled": 0}
    for m in mails:
        ev = await classify.classify_and_store(db, user_id, m, apps)
        if ev is None:
            continue
        if ev.needs_reply:
            counts["needs_reply"] += 1
        app = match.apply_update(db, ev, apps)
        if app:
            counts["updated"] += 1
            if ev.bucket == "interview":
                try:
                    if await schedule_interview(db, tok, app, m, rlog):
                        counts["interviews_scheduled"] += 1
                except Exception as e:
                    rlog(f"interview slot for #{app.id}: {type(e).__name__}: {str(e)[:120]}")
        elif ev.bucket in ("rejection", "interview", "screening", "offer"):
            counts["unmatched"] += 1
    db.commit()
    rlog(f"inbox: {counts}")
    return counts


async def schedule_interview(db: Session, tok: OAuthToken, app: Application, m: dict, rlog) -> bool:
    """Read a confirmed slot out of an interview mail; record it and put it on the calendar when allowed."""
    slot = await cal.extract_slot(m.get("sender", ""), m.get("subject", ""), m.get("body", ""), m.get("received_at"))
    if not slot:
        return False
    existing = (app.submission or {}).get("interview") or {}
    if existing.get("start") == slot["start"]:
        return False
    info = {**slot, "source_message_id": m["id"], "event_id": existing.get("event_id", "")}
    if cal.can_calendar(tok) and not info["event_id"]:
        desc = f"{app.posting.company} — {app.posting.title}\nPosting: {app.posting.url}\nFrom mail: {m.get('subject', '')}"
        info["event_id"] = await cal.create_event(tok, f"Interview: {app.posting.company} — {app.posting.title}", desc, slot)
        rlog(f"#{app.id} interview {slot['start']} added to Google Calendar")
    else:
        rlog(f"#{app.id} interview slot {slot['start']} recorded (calendar scope not granted)" if not cal.can_calendar(tok)
             else f"#{app.id} interview slot updated to {slot['start']}")
    app.submission = {**(app.submission or {}), "interview": info}
    app.move(app.status, f"interview on {slot['start'][:16].replace('T', ' ')}")
    return True


async def portal_statuses(db: Session, user_id: int, browser, prof: Profile, rlog) -> dict:
    """Read each portal's 'applied jobs' page and advance statuses it reveals."""
    import re
    out: dict = {}
    live = db.scalars(select(Application).join(Posting).where(
        Application.user_id == user_id, Application.status.in_(LIVE_STATUSES + ("incomplete",)))).all()
    if not live:
        return out
    by_key = {a.posting.url_key: a for a in live}
    by_role = {a.posting.role_key: a for a in live}
    for name in prof.submission.portals:
        adapter = ADAPTERS.get(name)
        ps = db.scalar(select(PortalSession).where(PortalSession.user_id == user_id, PortalSession.portal == name))
        if not adapter or not ps or ps.status != "connected":
            continue
        try:
            rows = await adapter.applied_status(await browser.page(name))
        except Exception as e:
            rlog(f"{name}: applied-status scrape failed: {e}")
            continue
        changed = 0
        for r in rows:
            app = by_key.get(canon_url(r.get("url", "")))
            if not app and r.get("company") and r.get("title"):
                app = by_role.get(role_key(r.get("company"), r.get("title")))
            if not app:
                continue
            status_txt = r.get("status", "")
            for status, pat in STATUS_WORDS:
                if re.search(pat, status_txt, re.I):
                    if app.move(status, f"{name}: {status_txt[:80]}"):
                        changed += 1
                    break
        out[name] = {"rows": len(rows), "updated": changed}
        await humanize.pause(1, 2)
    return out
