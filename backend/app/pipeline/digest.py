"""Mail to the user themselves: the weekly digest and short notifications when something
needs them. Sent through the same account as recruiter mail and logged as outbound."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.profile_schema import Profile
from app.db.models import Application, HumanTask, OutboundEmail, Posting, Run, User, utcnow
from app.inbox import outbound

log = logging.getLogger(__name__)
POSITIVE = ("screening", "interviewing", "offer")


def _label(s: str) -> str:
    return s.replace("_", " ")


def build_digest(db: Session, user: User, days: int = 7) -> tuple[str, str]:
    since = datetime.now(timezone.utc) - timedelta(days=days)
    apps = db.scalars(select(Application).join(Posting).where(Application.user_id == user.id)).all()
    def events(status):
        out = []
        for a in apps:
            for h in a.history or []:
                if h.get("status") == status and (h.get("at") or "") >= since.isoformat():
                    out.append(a); break
        return out
    applied, screening, interviewing, offers, rejected = (events(s) for s in ("applied", "screening", "interviewing", "offer", "rejected"))
    discovered = [a for a in apps if (a.history or [{}])[0].get("at", "") >= since.isoformat()]
    tasks = db.scalars(select(HumanTask).where(HumanTask.user_id == user.id, HumanTask.resolved.is_(False))).all()
    runs = db.scalars(select(Run).where(Run.user_id == user.id, Run.started_at >= since)).all()
    emails = db.scalars(select(OutboundEmail).where(OutboundEmail.user_id == user.id, OutboundEmail.status == "sent",
                                                    OutboundEmail.sent_at >= since)).all()
    upcoming = sorted([a for a in apps if (a.submission or {}).get("interview", {}).get("start", "") >= datetime.now().isoformat()],
                      key=lambda a: a.submission["interview"]["start"])
    lines = [f"Your job agent, week ending {datetime.now().strftime('%d %b')}", "",
             f"Runs: {len(runs)} · discovered {len(discovered)} · applied {len(applied)} · e-mails sent {len(emails)}",
             f"Replies: screening {len(screening)} · interviews {len(interviewing)} · offers {len(offers)} · rejections {len(rejected)}", ""]
    if upcoming:
        lines.append("Upcoming interviews:")
        lines += [f"  • {datetime.fromisoformat(a.submission['interview']['start']).strftime('%a %d %b %H:%M')} — {a.posting.company}: {a.posting.title}" for a in upcoming[:5]]
        lines.append("")
    if interviewing or screening or offers:
        lines.append("Conversations this week:")
        lines += [f"  • {a.posting.company} — {a.posting.title} ({_label(a.status)})" for a in (offers + interviewing + screening)[:10]]
        lines.append("")
    if applied:
        lines.append("Applied this week:")
        lines += [f"  • {a.posting.company} — {a.posting.title} via {(a.submission or {}).get('channel') or a.posting.source}" for a in applied[:15]]
        if len(applied) > 15:
            lines.append(f"  … and {len(applied) - 15} more")
        lines.append("")
    if tasks:
        lines.append(f"Waiting on you ({len(tasks)}):")
        lines += [f"  • {t.title}" for t in tasks[:8]]
        lines.append("")
    lines.append("Open the dashboard for details and to approve anything pending.")
    subject = f"Job agent weekly: {len(applied)} applied, {len(screening) + len(interviewing) + len(offers)} in conversation"
    return subject, "\n".join(lines)


async def send_self(db: Session, user: User, subject: str, body: str, kind: str = "notification") -> bool:
    prof = Profile.model_validate(user.profile.data or {}) if user.profile else Profile()
    sender = outbound.resolve_sender(db, user.id, prof.identity.full_name)
    to = prof.identity.email or user.email
    if not sender or not to:
        log.info("notify: no sender or address for user %s", user.id)
        return False
    rec = OutboundEmail(user_id=user.id, to_addr=to, subject=subject, body=body, kind=kind)
    db.add(rec)
    db.flush()
    ok = await asyncio.to_thread(outbound.deliver, rec, sender, None)
    db.commit()
    return ok


async def send_digest(db: Session, user: User) -> bool:
    subject, body = build_digest(db, user)
    return await send_self(db, user, subject, body, kind="digest")


def digest_due(prof: Profile, now: datetime, last_sent: datetime | None) -> bool:
    if not prof.submission.digest_enabled or now.weekday() != prof.submission.digest_weekday:
        return False
    return not last_sent or (now - last_sent) > timedelta(days=6)


async def notify_after_run(db: Session, user: User, counts: dict, rlog) -> None:
    """One short mail per run when something needs the user or a conversation moved."""
    prof = Profile.model_validate(user.profile.data or {})
    if not prof.submission.notify_email:
        return
    needs = counts.get("needs_human", 0)
    inbox = counts.get("inbox") or {}
    moved = inbox.get("updated", 0)
    if not needs and not moved:
        return
    parts = []
    if needs:
        parts.append(f"{needs} item{'s' if needs != 1 else ''} need you (approvals, questions or logins)")
    if moved:
        parts.append(f"{moved} application{'s' if moved != 1 else ''} changed status from recruiter mail")
    subject = "Job agent: " + " · ".join(parts)
    body = subject + "\n\nOpen Needs you / Pipeline on the dashboard. This is an automated note from your own agent."
    ok = await send_self(db, user, subject, body)
    rlog(f"notification e-mail {'sent' if ok else 'not sent'}: {subject}")
