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

from app.core.identity import role_key
from app.core.profile_schema import Profile
from app.db.models import LIVE_STATUSES, REAPPLYABLE, Application, HumanTask, OAuthToken, OutboundEmail, Posting, utcnow
from app.inbox import gmail_client, outbound
from app.llm import prompts, router

FOLLOWABLE = ("applied", "incomplete")
JOBISH = re.compile(r"job|opportunit|position|role|opening|vacanc|hiring|interview|resume|\bcv\b|profile|developer|"
                    r"engineer|requirement|application|applied|jd\b", re.I)
ROLEISH = re.compile(r"developer|engineer|designer|manager|lead|architect|analyst|consultant|intern|specialist|sde|"
                     r"frontend|front-end|backend|full.?stack|react|ui|ux|programmer|scientist|devops|qa|tester", re.I)
SUBJECT_PATTERNS = [
    # "Job Opportunity at Stewart Title (Frontend Developer)"
    re.compile(r"(?:opportunity|opening|position|role|hiring|vacancy)\s+(?:at|with|@|for)\s+(?P<company>[^()\-–|:]+?)\s*\((?P<title>[^)]+)\)", re.I),
    # "Frontend Developer at Acme" / "Application for Frontend Developer @ Acme"
    re.compile(r"(?P<title>[^()\-–|:]+?)\s+(?:at|@|with)\s+(?P<company>[^()\-–|:]+)", re.I),
    # "Frontend Developer - Acme" / "Frontend Developer | Acme"
    re.compile(r"(?P<title>[^()\-–|:]+?)\s*[-–|]\s*(?P<company>[^()\-–|:]+)", re.I),
]
TITLE_PREFIX = re.compile(r"^\s*(application|applying|apply|applied|regarding|re|ref|interest(ed)?|candidature|cv|resume)\s*(for|in|:|-)?\s*(the\s+)?", re.I)


def parse_subject(subject: str) -> tuple[str, str]:
    """(company, title) from a recruiter-thread subject, or ('', '') when not confident."""
    s = re.sub(r"^\s*((re|fw|fwd)\s*:\s*)+", "", subject or "", flags=re.I)
    s = re.sub(r"^.*?::\s*", "", s)  # "As Discussed :: Job Opportunity …"
    for pat in SUBJECT_PATTERNS:
        m = pat.search(s)
        if not m:
            continue
        company = m.group("company").strip(" .,")
        title = TITLE_PREFIX.sub("", m.group("title")).strip(" .,")
        if ROLEISH.search(title) and 2 <= len(company) <= 60 and 3 <= len(title) <= 80 and not ROLEISH.search(company.split()[0]):
            return company, title
    return "", ""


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


def gmail_link(account: str, message_id: str) -> str:
    return f"https://mail.google.com/mail/?authuser={account}#all/{message_id}"


async def application_from_mail(db: Session, user_id: int, tok: OAuthToken, my_email: str, m: dict, to: str):
    """A recruiter conversation the pipeline never saw (e.g. a JD mailed to the user, who
    replied with interest) becomes an application in its own right."""
    subject, body = m.get("subject", ""), m.get("body", "")
    if not JOBISH.search(f"{subject} {body[:600]}"):
        return None
    company, title = parse_subject(subject)
    inbound = None
    if m.get("thread_id"):
        try:
            inbound = await gmail_client.thread_inbound(tok, m["thread_id"], my_email)
        except Exception:
            inbound = None
    if not (company and title):
        try:
            res = await router.complete(prompts.load("thread_extract").format(
                to=to, subject=subject, body=body[:1500], inbound=((inbound or {}).get("body") or "")[:1500]),
                want_json=True, max_tokens=300, temperature=0.0)
            d = res.data if isinstance(res.data, dict) else {}
            if not d.get("is_job_conversation") or float(d.get("confidence") or 0) < 0.6:
                return None
            company = company or str(d.get("company") or "").strip()
            title = title or str(d.get("title") or "").strip()
        except router.LLMUnavailable:
            return None
    if not company or not title:
        return None
    rk = role_key(company, title)
    existing = db.scalar(select(Application).join(Posting).where(Application.user_id == user_id, Posting.role_key == rk,
                                                                 Application.status.notin_(REAPPLYABLE)))
    if existing:
        return existing
    key = f"email:{m.get('thread_id') or m['id']}"
    link = gmail_link(my_email, m["id"])
    posting = Posting(user_id=user_id, source="email", external_id=m.get("thread_id", ""), url=link, url_key=key, role_key=rk,
                      company=company[:255], title=title[:255], description=((inbound or {}).get("body") or body)[:12000],
                      contact_emails=[to], raw={"recruiter": (inbound or {}).get("from", ""), "subject": subject})
    db.add(posting)
    db.flush()
    app = Application(user_id=user_id, posting_id=posting.id, status="discovered",
                      history=[{"at": utcnow().isoformat(timespec="seconds"), "status": "discovered", "note": "from your Gmail"}])
    db.add(app)
    db.flush()
    app.applied_at = m.get("sent_at")
    app.submission = {"channel": "email_manual", "url": link, "mode": "manual", "outcome": "applied", "verdict": "confirmed",
                      "reason": f"you e-mailed {to}", "at": (m.get("sent_at") or utcnow()).isoformat(timespec="seconds")}
    return app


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
    my_email = tok.account_email or ""
    matched = created = looked = 0
    for m in mails:
        if m.get("rfc_id") and m["rfc_id"] in known:
            continue  # one of our own sends, seen under its RFC id
        tos = parse_addresses(m.get("to", ""))
        to = next((t for t in tos if t in addr_index), tos[0] if tos else "")
        if not to or (my_email and to == my_email.lower()):
            continue
        app = match_sent_mail(m, addr_index, apps)
        if not app and looked < 15:
            looked += 1
            app = await application_from_mail(db, user_id, tok, my_email, m, to)
            if app:
                created += 1
                apps.insert(0, app)
                addr_index.setdefault(to, []).insert(0, app)
        if not app:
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
    rlog(f"sent-mail sync: {len(mails)} new sent mails scanned, {matched} matched to applications ({created} new from recruiter threads)")
    return {"scanned": len(mails), "matched": matched, "new_applications": created}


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
            replied = await gmail_client.recruiter_replied(tok, my_email, to, thread_id,
                                                           last_touch.replace(tzinfo=last_touch.tzinfo or timezone.utc))
        except Exception as e:
            rlog(f"#{app.id} follow-up: could not check Gmail for a reply ({type(e).__name__}); not sending")
            continue
        if replied:
            counts["replied"] += 1
            app.submission = {**(app.submission or {}), "follow_up": {"to": to, "status": "replied",
                                                                      "checked_at": now.isoformat(timespec='seconds')}}
            rlog(f"#{app.id} follow-up: {to} already replied — nothing sent")
            continue
        recruiter = re.sub(r"\s*<.*", "", str((app.posting.raw or {}).get("recruiter") or "")).strip(' "')
        last_msg = sent[-1].body if sent else ""
        last_date = last_touch.strftime("%d %b") if last_touch else ""
        inbound = app.posting.description if app.posting.source == "email" else ""
        subject, body, by = await outbound.draft_follow_up(prof, facts, app.posting.company, app.posting.title,
                                                           orig_subject, days_since, recruiter, last_msg, last_date, inbound)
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
    from app.inbox.alerts import reconcile_old_alerts
    fixed = reconcile_old_alerts(db, user_id)
    if fixed:
        rlog(f"{fixed} old job-alert mails un-flagged as needing a reply")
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
