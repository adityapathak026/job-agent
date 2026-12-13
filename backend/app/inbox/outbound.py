"""Application e-mails to recruiter addresses found in a posting.

The user's own mailbox sends them: Gmail through the API when the OAuth grant includes
gmail.send, otherwise SMTP with an app password (both encrypted at rest). Nothing is sent in dry_run; approve_each queues a review task
holding the full draft; full_auto sends. The same address is never mailed twice for the
same role. Portal and no-reply senders are filtered upstream by core.contacts."""

from __future__ import annotations

import base64
import json
import logging
import mimetypes
import smtplib
from dataclasses import asdict, dataclass, field
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.profile_schema import Profile
from app.db.models import OAuthToken, OutboundEmail, utcnow
from app.inbox import gmail_oauth
from app.llm import prompts, router

log = logging.getLogger(__name__)
PROVIDER = "smtp"


@dataclass
class SmtpConfig:
    host: str
    port: int
    username: str
    password: str
    from_name: str = ""
    from_addr: str = ""  # defaults to username

    @property
    def sender(self) -> str:
        return self.from_addr or self.username


def load_config(db: Session, user_id: int) -> SmtpConfig | None:
    tok = db.scalar(select(OAuthToken).where(OAuthToken.user_id == user_id, OAuthToken.provider == PROVIDER))
    if not tok:
        return None
    try:
        return SmtpConfig(**json.loads(gmail_oauth.decrypt(tok.encrypted)))
    except Exception as e:  # key rotated or row corrupt: treat as not configured, never crash a run
        log.warning("smtp config unreadable for user %s: %s", user_id, e)
        return None


def save_config(db: Session, user_id: int, cfg: SmtpConfig) -> None:
    tok = db.scalar(select(OAuthToken).where(OAuthToken.user_id == user_id, OAuthToken.provider == PROVIDER)) or \
        OAuthToken(user_id=user_id, provider=PROVIDER)
    tok.encrypted = gmail_oauth.encrypt(json.dumps(asdict(cfg)))
    tok.account_email = cfg.sender
    db.add(tok)


def delete_config(db: Session, user_id: int) -> None:
    tok = db.scalar(select(OAuthToken).where(OAuthToken.user_id == user_id, OAuthToken.provider == PROVIDER))
    if tok:
        db.delete(tok)


@dataclass
class GmailSender:
    """Sends through the Gmail API with the user's OAuth grant (needs gmail.send)."""
    tok: OAuthToken
    from_addr: str
    from_name: str = ""
    _creds: object = field(default=None, repr=False)

    @property
    def sender(self) -> str:
        return self.from_addr

    def creds(self):
        if self._creds is None:
            self._creds = gmail_oauth.creds_from_token(self.tok.encrypted)
        return self._creds


Sender = SmtpConfig | GmailSender


def resolve_sender(db: Session, user_id: int, from_name: str = "") -> Sender | None:
    """Gmail OAuth with the send scope wins; an SMTP account is the fallback."""
    g = db.scalar(select(OAuthToken).where(OAuthToken.user_id == user_id, OAuthToken.provider == "gmail"))
    if g and g.account_email and gmail_oauth.can_send(g.encrypted):
        return GmailSender(tok=g, from_addr=g.account_email, from_name=from_name)
    return load_config(db, user_id)


def _smtp(cfg: SmtpConfig) -> smtplib.SMTP:
    if int(cfg.port) == 465:
        s = smtplib.SMTP_SSL(cfg.host, int(cfg.port), timeout=30)
    else:
        s = smtplib.SMTP(cfg.host, int(cfg.port), timeout=30)
        s.starttls()
    s.login(cfg.username, cfg.password)
    return s


def test_login(cfg: SmtpConfig) -> None:
    """Raises smtplib.SMTPException / OSError on failure."""
    with _smtp(cfg):
        pass


def should_email(policy: str, portal_outcome: str, contacts: list[str], already_mailed: set[str]) -> tuple[str, str]:
    """Decide whether to e-mail and whom. Returns (address, reason); address '' = no."""
    if policy == "off" or not contacts:
        return "", "policy off" if policy == "off" else "no recruiter address in the posting"
    if policy == "fallback" and portal_outcome in ("applied", "dry_run", "skipped"):
        return "", f"portal path ended in {portal_outcome}; fallback not needed"
    for addr in contacts:
        if addr.lower() not in already_mailed:
            return addr.lower(), "ok"
    return "", "every address was already mailed for this role"


def fallback_draft(prof: Profile, company: str, title: str) -> tuple[str, str]:
    """Deterministic template from profile facts only, used when no model tier answers."""
    i, e, p = prof.identity, prof.employment, prof.pitch
    subject = f"{title} — {i.full_name}".strip(" —")
    lines = [f"Hello {company} hiring team,".replace("  ", " ") if company else "Hello,", ""]
    lead = f"I am applying for the {title} role" + (f" at {company}" if company else "") + "."
    if p.headline:
        lead += f" I am {p.headline.strip().rstrip('.')}."
    lines.append(lead)
    if e.total_experience_years:
        yrs = int(e.total_experience_years) if float(e.total_experience_years).is_integer() else e.total_experience_years
        cur = f" currently at {e.current_company}" if e.current_company and e.currently_employed else ""
        lines.append(f"I have {yrs} years of experience{cur}, working mainly with {', '.join(prof.skills.core[:5])}.")
    if p.highlights:
        lines.append(p.highlights[0].rstrip(".") + ".")
    facts = []
    if e.notice_period_days:
        facts.append(f"my notice period is {e.notice_period_days} days")
    if i.location:
        facts.append(f"I am based in {i.location}")
    if facts:
        sentence = " and ".join(facts)
        lines.append(sentence[0].upper() + sentence[1:] + ".")
    lines += ["My résumé is attached. I would welcome a conversation about the role.", "",
              "Regards,", i.full_name, " · ".join(x for x in (i.phone, i.email, i.linkedin or "") if x)]
    return subject, "\n".join(lines)


async def draft(prof: Profile, facts: list[tuple[str, str]], company: str, title: str, description: str) -> tuple[str, str, str]:
    """(subject, body, drafted_by). Model first, grounded in the profile; template otherwise."""
    from app.core.answers import _grounding
    jd = f"Company: {company}\nTitle: {title}\n{description}".strip()[:4000]
    try:
        res = await router.complete(prompts.load("email_apply").format(jd=jd), system=_grounding(prof, facts),
                                    want_json=True, max_tokens=700, temperature=0.3)
        d = res.data if isinstance(res.data, dict) else {}
        subject, body = str(d.get("subject", "")).strip(), str(d.get("body", "")).strip()
        if len(subject) > 5 and len(body) > 80:
            return subject[:200], body[:4000], f"{res.provider}/{res.model}"
    except router.LLMUnavailable as e:
        log.warning("email draft degraded: %s", e)
    subject, body = fallback_draft(prof, company, title)
    return subject, body, "template"


@dataclass
class SendResult:
    message_id: str          # Gmail id (API) or RFC Message-ID (SMTP)
    thread_id: str = ""      # Gmail only
    rfc_id: str = ""         # our Message-ID header, for In-Reply-To on follow-ups


def build_message(sender: Sender, to_addr: str, subject: str, body: str, resume_path: str | None,
                  in_reply_to: str = "") -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = formataddr((sender.from_name or sender.sender, sender.sender))
    msg["To"] = to_addr
    msg["Subject"] = subject
    msg["Message-ID"] = make_msgid()
    msg["Date"] = formatdate(localtime=True)
    if in_reply_to:
        msg["In-Reply-To"] = in_reply_to
        msg["References"] = in_reply_to
    msg.set_content(body)
    if resume_path and Path(resume_path).exists():
        ctype, _ = mimetypes.guess_type(resume_path)
        maintype, subtype = (ctype or "application/octet-stream").split("/", 1)
        msg.add_attachment(Path(resume_path).read_bytes(), maintype=maintype, subtype=subtype,
                           filename=Path(resume_path).name)
    return msg


def send(sender: Sender, to_addr: str, subject: str, body: str, resume_path: str | None,
         in_reply_to: str = "", thread_id: str = "") -> SendResult:
    """Blocking. Raises on any transport failure."""
    msg = build_message(sender, to_addr, subject, body, resume_path, in_reply_to)
    if isinstance(sender, GmailSender):
        from googleapiclient.discovery import build

        creds = sender.creds()
        before = creds.token
        svc = build("gmail", "v1", credentials=creds, cache_discovery=False)
        raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
        payload = {"raw": raw, **({"threadId": thread_id} if thread_id else {})}
        res = svc.users().messages().send(userId="me", body=payload).execute()
        if creds.token != before:  # refreshed during the call: keep the new token
            sender.tok.encrypted = gmail_oauth.creds_to_encrypted(creds)
        return SendResult(res.get("id") or msg["Message-ID"], res.get("threadId", ""), msg["Message-ID"])
    with _smtp(sender) as s:
        s.send_message(msg)
    return SendResult(msg["Message-ID"], "", msg["Message-ID"])


def deliver(rec: OutboundEmail, sender: Sender, resume_path: str | None) -> bool:
    """Blocking send that records the result on the row. Never raises."""
    try:
        # Only the first application mail carries the résumé; follow-ups ride the same thread.
        attach = resume_path if (rec.kind or "application") == "application" else None
        r = send(sender, rec.to_addr, rec.subject, rec.body, attach, in_reply_to=rec.in_reply_to or "",
                 thread_id=rec.thread_id or "")
        rec.message_id, rec.rfc_message_id = r.message_id, r.rfc_id
        rec.thread_id = r.thread_id or rec.thread_id or ""
        rec.status, rec.sent_at, rec.error = "sent", utcnow(), ""
        return True
    except Exception as e:
        rec.status, rec.error = "failed", f"{type(e).__name__}: {str(e)[:200]}"
        log.warning("outbound #%s to %s failed: %s", rec.id, rec.to_addr, rec.error)
        return False


def follow_up_template(prof: Profile, company: str, title: str, original_subject: str, days_since: int,
                       last_date: str = "", last_message: str = "") -> tuple[str, str]:
    """Deterministic follow-up from profile facts only. Refers to the previous mail when there was one."""
    i = prof.identity
    subject = f"Re: {original_subject}" if original_subject and not original_subject.lower().startswith("re:") \
        else (original_subject or f"Following up: {title} — {i.full_name}".strip(" —"))
    when = "a couple of days ago" if days_since <= 3 else f"{days_since} days ago"
    if last_message:
        opener = (f"I wrote to you on {last_date} about the {title} role" + (f" at {company}" if company else "") +
                  " and have not heard back yet. Could you let me know the next steps, or whether the role is still open?")
    else:
        opener = (f"I applied for the {title} role" + (f" at {company}" if company else "") +
                  f" {when} and wanted to check whether it is still open and if there is anything else you need from me.")
    lines = ["Hello,", "", opener,
             "I remain very interested and am available for a conversation at your convenience.", "",
             "Thank you,", i.full_name, " · ".join(x for x in (i.phone, i.email) if x)]
    return subject, "\n".join(lines)


async def draft_follow_up(prof: Profile, facts: list[tuple[str, str]], company: str, title: str,
                          original_subject: str, days_since: int, recruiter: str = "",
                          last_message: str = "", last_date: str = "", inbound: str = "") -> tuple[str, str, str]:
    """Grounded in the profile AND the actual thread, so the mail continues the conversation."""
    from app.core.answers import _grounding
    try:
        res = await router.complete(prompts.load("email_follow_up").format(
            company=company, title=title, recruiter=recruiter or "(unknown)",
            original_subject=original_subject or "(applied through the company's form)", days=days_since,
            last_date=last_date or "earlier", last_message=(last_message or "(none: the application went through a form)")[:1500],
            inbound=(inbound or "")[:1500]), system=_grounding(prof, facts), want_json=True,
            max_tokens=450, temperature=0.3)
        d = res.data if isinstance(res.data, dict) else {}
        subject, body = str(d.get("subject", "")).strip(), str(d.get("body", "")).strip()
        if original_subject:
            subject = original_subject if original_subject.lower().startswith("re:") else f"Re: {original_subject}"
        if len(subject) > 3 and len(body) > 40:
            return subject[:200], body[:2000], f"{res.provider}/{res.model}"
    except router.LLMUnavailable as e:
        log.warning("follow-up draft degraded: %s", e)
    subject, body = follow_up_template(prof, company, title, original_subject, days_since, last_date, last_message)
    return subject, body, "template"


def already_mailed(db: Session, user_id: int, role_key: str) -> set[str]:
    """Addresses that already received a sent mail for this role (company+title)."""
    from app.db.models import Application, Posting
    rows = db.execute(select(OutboundEmail.to_addr).join(Application, Application.id == OutboundEmail.application_id)
                      .join(Posting, Posting.id == Application.posting_id)
                      .where(OutboundEmail.user_id == user_id, OutboundEmail.status == "sent",
                             Posting.role_key == role_key)).all()
    return {r[0].lower() for r in rows}
