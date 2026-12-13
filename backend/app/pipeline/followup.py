"""Follow-ups and recognition of the user's own recruiter mail.

Runs at the end of every cycle and from "Sync mail now". Requires Gmail (read) so that a
follow-up is never sent to someone who already replied. Two passes:

1. sync_sent — mail the user sent from the connected Gmail to a recruiter address we know
   (or whose subject names the company and role) is logged as a manual touch: the
   application counts as applied, any pending agent draft for it is dropped, and the
   follow-up clock restarts from that mail.
2. run_followups — for applications that are applied/incomplete, were last touched more
   than follow_up_days ago, have fewer than max_follow_ups follow-ups, and show no reply in
   Gmail, draft one follow-up and send it in the original thread under the user's mode."""

from __future__ import annotations

import asyncio
import re
from datetime import datetime, timedelta, timezone
from email.utils import getaddresses

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.profile_schema import Profile
from app.db.models import LIVE_STATUSES, Application, HumanTask, OAuthToken, OutboundEmail, Posting, utcnow
from app.inbox import gmail_client, outbound

FOLLOWABLE = ("applied", "incomplete")


def parse_addresses(header: str) -> list[str]:
    return [a.lower() for _, a in getaddresses([header or ""]) if a]


def due(last_touch: datetime | None, days: int, now: datetime, follow_ups_sent: int, max_follow_ups: int) -> bool:
    if not last_touch or follow_ups_sent >= max_follow_ups:
        return False
    if last_touch.tzinfo is None:
        last_touch = last_touch.replace(tzinfo=timezone.utc)
    return last_touch + timedelta(days=max(days, 1)) <= now


def match_sent_mail(mail: dict, addr_index: dict[str, list], apps: list) -> object | None:
    """Pure: which application a sent mail belongs to. Address first, then company+role in the subject."""
    for addr in parse_addresses(mail.get("to", "")) + parse_addresses(mail.get("cc", "")):
        if addr in addr_index:
            return addr_index[addr][0]
    subject = (mail.get("subject") or "").lower()
    if not subject:
        return None
    for app in apps:
        company = (app.posting.company or "").lower().strip()
        if len(company) < 3 or company not in subject:
            continue
        words = [w for w in re.findall(r"[a-z]+", (app.posting.title or "").lower()) if len(w) > 3]
        if any(w in subject for w in words):
            return app
    return None


def _task(db: Session, user_id: int, title: str, payload: dict, app_id: int) -> None:
    if db.scalar(select(HumanTask).where(HumanTask.user_id == user_id, HumanTask.title == title, HumanTask.resolved.is_(False))):
        return
    db.add(HumanTask(user_id=user_id, kind="review", title=title, payload=payload, application_id=app_id))


async def sync_sent(db: Session, user_id: int, tok: OAuthToken, rlog) -> dict:
    apps = db.scalars(select(Application).join(Posting).where(
        Application.user_id == user_id, Application.status.notin_(("skipped", "expired", "rejected")))
        .order_by(Application.id.desc())).all()
    addr_index: dict[str, list] = {}
    for a in apps:
        for addr in (a.posting.contact_emails or []):
            addr_index.setdefault(addr.lower(), []).append(a)
    outs = db.scalars(select(OutboundEmail).where(OutboundEmail.user_id == user_id)).all()
    by_id = {a.id: a for a in apps}
    for o in outs:
        if o.application_id in by_id:
            addr_index.setdefault(o.to_addr.lower(), []).append(by_id[o.application_id])
    known = {o.message_id for o in outs if o.message_id} | {o.rfc_message_id for o in outs if o.rfc_message_id}
    mails = await gmail_client.fetch_sent(tok, days=30, known_ids=known)
    matched = 0
    for m in mails:
        if m.get("rfc_id") and m["rfc_id"] in known:
            continue  # one of our own sends, seen under its RFC id
        app = match_sent_mail(m, addr_index, apps)
        if not app:
            continue
        tos = parse_addresses(m.get("to", ""))
        to = next((t for t in tos if t in addr_index), tos[0] if tos else "")
        if not to:
            continue
        rec = OutboundEmail(user_id=user_id, application_id=app.id, to_addr=to, subject=m.get("subject", "")[:500],
                            body=m.get("body", ""), kind="manual", status="sent", message_id=m["id"],
                            thread_id=m.get("thread_id", ""), rfc_message_id=m.get("rfc_id", ""),
                            sent_at=m.get("sent_at") or utcnow())
        db.add(rec)
        db.flush()
        if app.status not in LIVE_STATUSES:
            app.move("applied", f"you e-mailed {to} yourself: {m.get('subject', '')[:60]}")
        else:
            app.move(app.status, f"your own e-mail to {to} noted")
        # The user has already written to this recruiter: drop any draft the agent was holding.
        for d in db.scalars(select(OutboundEmail).where(OutboundEmail.application_id == app.id,
                                                        OutboundEmail.status.in_(("awaiting_approval", "draft")))).all():
            d.status, d.error = "skipped", "you e-mailed this recruiter yourself"
            for t in db.scalars(select(HumanTask).where(HumanTask.application_id == app.id, HumanTask.resolved.is_(False))).all():
                if ((t.payload or {}).get("email") or {}).get("outbound_id") == d.id:
                    t.resolved, t.resolved_at, t.resolution = True, utcnow(), {"skipped": "sent manually"}
        app.submission = {**(app.submission or {}), "email": {"to": to, "subject": m.get("subject", ""), "via": "manual",
                                                              "status": "sent", "outbound_id": rec.id,
                                                              "at": (m.get("sent_at") or utcnow()).isoformat(timespec="seconds")}}
        matched += 1
    rlog(f"sent-mail sync: {len(mails)} new sent mails scanned, {matched} matched to applications")
    return {"scanned": len(mails), "matched": matched}


async def run_followups(db: Session, user_id: int, prof: Profile, facts: list[tuple[str, str]], mode: str,
                        sender, tok: OAuthToken, rlog) -> dict:
    s = prof.submission
    counts = {"due": 0, "replied": 0, "sent": 0, "drafted": 0, "awaiting": 0, "failed": 0}
    now = datetime.now(timezone.utc)
    my_email = tok.account_email or prof.identity.email
    apps = db.scalars(select(Application).join(Posting).where(
        Application.user_id == user_id, Application.status.in_(FOLLOWABLE))).all()
    for app in apps:
        outs = db.scalars(select(OutboundEmail).where(OutboundEmail.application_id == app.id)
                          .order_by(OutboundEmail.id)).all()
        sent = [o for o in outs if o.status == "sent"]
        follow_ups = [o for o in outs if (o.kind or "application") == "follow_up"]
        if sent:
            last, first = sent[-1], sent[0]
            to, last_touch, thread_id = last.to_addr, last.sent_at, last.thread_id or first.thread_id or ""
            in_reply_to, orig_subject = first.rfc_message_id or last.rfc_message_id or "", first.subject
        else:
            contacts = app.posting.contact_emails or []
            if not contacts:
                continue
            to, last_touch, thread_id, in_reply_to, orig_subject = contacts[0], app.applied_at, "", "", ""
        if not due(last_touch, s.follow_up_days, now, len([f for f in follow_ups if f.status == "sent"]), s.max_follow_ups):
            continue
        if any(f.status in ("awaiting_approval", "draft") and f.created_at and
               f.created_at.replace(tzinfo=f.created_at.tzinfo or timezone.utc) >= last_touch.replace(tzinfo=last_touch.tzinfo or timezone.utc)
               for f in follow_ups):
            continue  # a follow-up for this touch is already waiting on the user
        counts["due"] += 1
        days_since = max((now - last_touch.replace(tzinfo=last_touch.tzinfo or timezone.utc)).days, 1)
        try:
            replied = await gmail_client.recruiter_replied(tok, my_email, to, thread_id, days_since + 1)
        except Exception as e:
            rlog(f"#{app.id} follow-up: could not check Gmail for a reply ({type(e).__name__}); not sending")
            continue
        if replied:
            counts["replied"] += 1
            app.submission = {**(app.submission or {}), "follow_up": {"to": to, "status": "replied",
                                                                      "checked_at": now.isoformat(timespec='seconds')}}
            rlog(f"#{app.id} follow-up: {to} already replied — nothing sent")
            continue
        subject, body, by = await outbound.draft_follow_up(prof, facts, app.posting.company, app.posting.title,
                                                           orig_subject, days_since)
        rec = OutboundEmail(user_id=user_id, application_id=app.id, to_addr=to, subject=subject, body=body,
                            kind="follow_up", thread_id=thread_id, in_reply_to=in_reply_to)
        db.add(rec)
        db.flush()
        n = len([f for f in follow_ups if f.status == "sent"]) + 1
        if mode == "dry_run":
            rec.status = "draft"
            counts["drafted"] += 1
        elif mode == "approve_each":
            rec.status = "awaiting_approval"
            counts["awaiting"] += 1
            _task(db, user_id, f"Approve follow-up #{n}: {app.posting.company} — {app.posting.title}",
                  {"email": {"to": to, "subject": subject, "body": body, "outbound_id": rec.id, "kind": "follow_up"},
                   "url": app.posting.url, "company": app.posting.company, "title": app.posting.title}, app.id)
        else:
            if await asyncio.to_thread(outbound.deliver, rec, sender, None):
                counts["sent"] += 1
            else:
                counts["failed"] += 1
        app.submission = {**(app.submission or {}), "follow_up": {"to": to, "status": rec.status, "n": n,
                                                                  "outbound_id": rec.id, "drafted_by": by,
                                                                  "at": now.isoformat(timespec="seconds")}}
        app.move(app.status, f"follow-up #{n} to {to}: {rec.status}")
        rlog(f"#{app.id} follow-up #{n} -> {to}: {rec.status} (after {days_since}d, drafted by {by})")
    return counts


async def mail_cycle(db: Session, user_id: int, prof: Profile, facts: list[tuple[str, str]], mode: str, rlog) -> dict:
    """Sent-mail recognition + follow-ups. Both need Gmail; without it they are skipped loudly."""
    tok = db.scalar(select(OAuthToken).where(OAuthToken.user_id == user_id, OAuthToken.provider == "gmail"))
    if not tok:
        rlog("follow-ups: Gmail not connected — your own recruiter mail is not tracked and no follow-ups are sent")
        return {"skipped": "gmail not connected"}
    out: dict = {}
    try:
        out["sent_sync"] = await sync_sent(db, user_id, tok, rlog)
    except Exception as e:
        rlog(f"sent-mail sync failed: {type(e).__name__}: {str(e)[:160]}")
        out["sent_sync"] = {"error": str(e)[:160]}
    db.commit()
    if not prof.submission.follow_up_enabled or prof.submission.email_applications == "off":
        out["follow_ups"] = {"skipped": "disabled in Settings"}
        return out
    sender = outbound.resolve_sender(db, user_id, prof.identity.full_name)
    if not sender:
        rlog("follow-ups: no sending account (allow sending on Gmail or add SMTP) — nothing sent")
        out["follow_ups"] = {"skipped": "no sending account"}
        return out
    out["follow_ups"] = await run_followups(db, user_id, prof, facts, mode, sender, tok, rlog)
    db.commit()
    return out
