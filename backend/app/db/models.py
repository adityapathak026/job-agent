from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text,
                        UniqueConstraint)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


# Application lifecycle. Statuses only move forward through the pipeline half; the
# outcome half (screening -> interviewing -> offer | rejected) is driven by the inbox.
STATUSES = [
    "discovered", "shortlisted", "applying", "needs_human", "applied", "incomplete",
    "skipped", "expired", "screening", "interviewing", "offer", "rejected",
]
LIVE_STATUSES = ("applied", "screening", "interviewing", "offer")
# A posting in one of these may be applied to again (it never went out).
REAPPLYABLE = ("discovered", "shortlisted", "expired", "skipped", "needs_human")
STATUS_RANK = {s: i for i, s in enumerate(STATUSES)}


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    name: Mapped[str] = mapped_column(String(255), default="")
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    paused: Mapped[bool] = mapped_column(Boolean, default=False)
    pause_reason: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    telegram_chat_id: Mapped[str | None] = mapped_column(String(32), default="")
    telegram_username: Mapped[str | None] = mapped_column(String(64), default="")
    telegram_link_code: Mapped[str | None] = mapped_column(String(32), default="")
    telegram_link_expires: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    profile: Mapped["Profile"] = relationship(back_populates="user", uselist=False,
                                              cascade="all, delete-orphan")


class Profile(Base):
    __tablename__ = "profiles"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True)
    data: Mapped[dict] = mapped_column(JSON, default=dict)  # core.profile_schema.Profile
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow,
                                                 onupdate=utcnow)
    user: Mapped[User] = relationship(back_populates="profile")


class ProfileFact(Base):
    """A screening question the user has answered once. Pattern-matched against future
    questions so the same thing is never asked twice."""
    __tablename__ = "profile_facts"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    question: Mapped[str] = mapped_column(Text)
    pattern: Mapped[str] = mapped_column(Text)  # normalised keywords used for matching
    answer: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Resume(Base):
    __tablename__ = "resumes"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    filename: Mapped[str] = mapped_column(String(255))
    path: Mapped[str] = mapped_column(Text)
    text: Mapped[str] = mapped_column(Text, default="")
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)
    focus: Mapped[str | None] = mapped_column(Text, default="")            # keywords this version is strongest for
    tailored_for: Mapped[int | None] = mapped_column(Integer)               # application id when generated per posting
    tailoring: Mapped[dict | None] = mapped_column(JSON, default=dict)      # what changed vs the base résumé
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PortalSession(Base):
    __tablename__ = "portal_sessions"
    __table_args__ = (UniqueConstraint("user_id", "portal"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    portal: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(16), default="never")  # never|connected|expired|paused
    last_checked: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    note: Mapped[str] = mapped_column(Text, default="")
    health: Mapped[dict | None] = mapped_column(JSON, default=dict)  # stop-loss counters: captchas, denials, failures


class Posting(Base):
    __tablename__ = "postings"
    __table_args__ = (UniqueConstraint("user_id", "url_key"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    source: Mapped[str] = mapped_column(String(32))  # linkedin|naukri|...|greenhouse|lever
    external_id: Mapped[str] = mapped_column(String(128), default="")
    url: Mapped[str] = mapped_column(Text)
    url_key: Mapped[str] = mapped_column(String(255), index=True)
    role_key: Mapped[str] = mapped_column(String(255), index=True)
    company: Mapped[str] = mapped_column(String(255), default="")
    title: Mapped[str] = mapped_column(String(255), default="")
    location: Mapped[str] = mapped_column(String(255), default="")
    salary: Mapped[str] = mapped_column(String(128), default="")
    experience: Mapped[str] = mapped_column(String(64), default="")
    posted: Mapped[str] = mapped_column(String(64), default="")
    easy_apply: Mapped[bool] = mapped_column(Boolean, default=False)
    apply_url: Mapped[str] = mapped_column(Text, default="")  # off-site / ATS link if any
    description: Mapped[str] = mapped_column(Text, default="")
    raw: Mapped[dict] = mapped_column(JSON, default=dict)
    contact_emails: Mapped[list] = mapped_column(JSON, default=list)  # recruiter addresses found in the post
    discovered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Application(Base):
    __tablename__ = "applications"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    posting_id: Mapped[int] = mapped_column(ForeignKey("postings.id"), index=True)
    status: Mapped[str] = mapped_column(String(16), default="discovered", index=True)
    score: Mapped[int | None] = mapped_column(Integer)
    breakdown: Mapped[dict] = mapped_column(JSON, default=dict)
    why: Mapped[str] = mapped_column(Text, default="")
    mode_at_submit: Mapped[str] = mapped_column(String(16), default="")
    resume_used: Mapped[str] = mapped_column(Text, default="")
    answers: Mapped[dict] = mapped_column(JSON, default=dict)  # question -> answer given
    evidence: Mapped[list] = mapped_column(JSON, default=list)  # screenshot paths
    notes: Mapped[str] = mapped_column(Text, default="")
    history: Mapped[list] = mapped_column(JSON, default=list)  # [{at, status, note}]
    # What actually went out, for the user to audit: channel, url, confirmation text,
    # résumé, answers, screenshots, verdict. Written once per submit attempt.
    submission: Mapped[dict] = mapped_column(JSON, default=dict)
    brief: Mapped[dict | None] = mapped_column(JSON, default=dict)  # interview prep, generated once a conversation starts
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow,
                                                 onupdate=utcnow)
    posting: Mapped[Posting] = relationship()

    def move(self, status: str, note: str = "", force: bool = False) -> bool:
        """Advance status. For the agent and the inbox classifier, outcome statuses never go
        backwards (a mis-read mail must not rewind an interview). A human correcting a
        mistake passes force=True and may move anything anywhere. Returns whether changed."""
        if status == self.status and not note:
            return False
        if not force and self.status in ("screening", "interviewing", "offer", "rejected") and \
                STATUS_RANK.get(status, 0) < STATUS_RANK[self.status]:
            return False
        self.status = status
        if status == "applied" and not self.applied_at:
            self.applied_at = utcnow()
        self.history = [*(self.history or []),
                        {"at": utcnow().isoformat(timespec="seconds"), "status": status,
                         "note": note}]
        if note:
            self.notes = (f"{self.notes} | {note}").strip(" |")
        return True


class HumanTask(Base):
    __tablename__ = "human_tasks"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    kind: Mapped[str] = mapped_column(String(16))  # question|login|otp|captcha|review|setup
    title: Mapped[str] = mapped_column(Text)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    application_id: Mapped[int | None] = mapped_column(ForeignKey("applications.id"))
    resolved: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    resolution: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # pushed to the phone


class Run(Base):
    __tablename__ = "runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    trigger: Mapped[str] = mapped_column(String(16), default="schedule")  # schedule|manual
    status: Mapped[str] = mapped_column(String(16), default="running")  # running|done|failed|aborted
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    counts: Mapped[dict] = mapped_column(JSON, default=dict)
    report: Mapped[str] = mapped_column(Text, default="")
    log_path: Mapped[str] = mapped_column(Text, default="")


class EmailEvent(Base):
    __tablename__ = "email_events"
    __table_args__ = (UniqueConstraint("user_id", "message_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    message_id: Mapped[str] = mapped_column(String(128))
    received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sender: Mapped[str] = mapped_column(Text, default="")
    subject: Mapped[str] = mapped_column(Text, default="")
    bucket: Mapped[str] = mapped_column(String(32), default="")  # rejection|interview|...
    confidence: Mapped[float] = mapped_column(Float, default=0)
    application_id: Mapped[int | None] = mapped_column(ForeignKey("applications.id"))
    needs_reply: Mapped[bool] = mapped_column(Boolean, default=False)
    summary: Mapped[str] = mapped_column(Text, default="")


class OAuthToken(Base):
    __tablename__ = "oauth_tokens"
    __table_args__ = (UniqueConstraint("user_id", "provider"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    provider: Mapped[str] = mapped_column(String(32))  # gmail
    encrypted: Mapped[bytes] = mapped_column(Text)  # Fernet token of the credentials JSON
    account_email: Mapped[str] = mapped_column(String(255), default="")
    last_sync: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CustomPortal(Base):
    """A job board the user added themselves: a search URL with {query} (and optional
    {location}) placeholders. Driven by the generic adapter + generic form filler."""
    __tablename__ = "custom_portals"
    __table_args__ = (UniqueConstraint("user_id", "name"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(32))          # slug, also the PortalSession key
    label: Mapped[str] = mapped_column(String(64), default="")
    search_url: Mapped[str] = mapped_column(Text)
    login_url: Mapped[str] = mapped_column(Text, default="")  # empty = public board, no login
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class OutboundEmail(Base):
    """Every recruiter e-mail: drafted by the agent (application, follow_up) or sent by the
    user themselves from the connected Gmail (manual, recognised after the fact)."""
    __tablename__ = "outbound_emails"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    application_id: Mapped[int | None] = mapped_column(ForeignKey("applications.id"), index=True)
    to_addr: Mapped[str] = mapped_column(String(255))
    subject: Mapped[str] = mapped_column(Text, default="")
    body: Mapped[str] = mapped_column(Text, default="")
    resume_name: Mapped[str] = mapped_column(String(255), default="")
    kind: Mapped[str | None] = mapped_column(String(16), default="application")  # application|follow_up|manual
    thread_id: Mapped[str | None] = mapped_column(String(64), default="")        # Gmail thread, for replies in-thread
    in_reply_to: Mapped[str | None] = mapped_column(String(255), default="")     # RFC Message-ID this answers
    rfc_message_id: Mapped[str | None] = mapped_column(String(255), default="")  # our own Message-ID header
    status: Mapped[str] = mapped_column(String(16), default="draft")  # draft|awaiting_approval|sent|failed|skipped
    error: Mapped[str] = mapped_column(Text, default="")
    message_id: Mapped[str] = mapped_column(String(255), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ChatMessage(Base):
    """A Telegram message the bot sent about a task, so a reply or button tap can be routed back."""
    __tablename__ = "chat_messages"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    chat_id: Mapped[str] = mapped_column(String(32), index=True)
    message_id: Mapped[int] = mapped_column(Integer)
    task_id: Mapped[int | None] = mapped_column(ForeignKey("human_tasks.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class GlobalFlag(Base):
    """Operator switches, e.g. the global kill switch ("paused")."""
    __tablename__ = "global_flags"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="")
