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
from email.utils import formataddr, make_msgid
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


def build_message(sender: Sender, to_addr: str, subject: str, body: str, resume_path: str | None) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = formataddr((sender.from_name or sender.sender, sender.sender))
    msg["To"] = to_addr
    msg["Subject"] = subject
    msg["Message-ID"] = make_msgid()
    msg.set_content(body)
    if resume_path and Path(resume_path).exists():
        ctype, _ = mimetypes.guess_type(resume_path)
        maintype, subtype = (ctype or "application/octet-stream").split("/", 1)
        msg.add_attachment(Path(resume_path).read_bytes(), maintype=maintype, subtype=subtype,
                           filename=Path(resume_path).name)
    return msg


def send(sender: Sender, to_addr: str, subject: str, body: str, resume_path: str | None) -> str:
    """Blocking. Returns the Message-ID. Raises on any transport failure."""
    msg = build_message(sender, to_addr, subject, body, resume_path)
    if isinstance(sender, GmailSender):
        from googleapiclient.discovery import build

        creds = sender.creds()
        before = creds.token
        svc = build("gmail", "v1", credentials=creds, cache_discovery=False)
        raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
        res = svc.users().messages().send(userId="me", body={"raw": raw}).execute()
        if creds.token != before:  # refreshed during the call: keep the new token
            sender.tok.encrypted = gmail_oauth.creds_to_encrypted(creds)
        return res.get("id") or msg["Message-ID"]
    with _smtp(sender) as s:
        s.send_message(msg)
    return msg["Message-ID"]


def deliver(rec: OutboundEmail, sender: Sender, resume_path: str | None) -> bool:
    """Blocking send that records the result on the row. Never raises."""
    try:
        rec.message_id = send(sender, rec.to_addr, rec.subject, rec.body, resume_path)
        rec.status, rec.sent_at, rec.error = "sent", utcnow(), ""
        return True
    except Exception as e:
        rec.status, rec.error = "failed", f"{type(e).__name__}: {str(e)[:200]}"
        log.warning("outbound #%s to %s failed: %s", rec.id, rec.to_addr, rec.error)
        return False


def already_mailed(db: Session, user_id: int, role_key: str) -> set[str]:
    """Addresses that already received a sent mail for this role (company+title)."""
    from app.db.models import Application, Posting
    rows = db.execute(select(OutboundEmail.to_addr).join(Application, Application.id == OutboundEmail.application_id)
                      .join(Posting, Posting.id == Application.posting_id)
                      .where(OutboundEmail.user_id == user_id, OutboundEmail.status == "sent",
                             Posting.role_key == role_key)).all()
    return {r[0].lower() for r in rows}
