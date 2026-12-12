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
from app.inbox import classify, gmail_client, match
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
    counts: dict = {"connected": True, "mails": len(mails), "updated": 0, "unmatched": 0, "needs_reply": 0}
    for m in mails:
        ev = await classify.classify_and_store(db, user_id, m, apps)
        if ev is None:
            continue
        if ev.needs_reply:
            counts["needs_reply"] += 1
        app = match.apply_update(db, ev, apps)
        if app:
            counts["updated"] += 1
        elif ev.bucket in ("rejection", "interview", "screening", "offer"):
            counts["unmatched"] += 1
    db.commit()
    rlog(f"inbox: {counts}")
    return counts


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
