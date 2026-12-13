from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import admin_user, current_user
from app.browser.session import BROWSER_LOCK
from app.db.models import (STATUSES, Application, EmailEvent, GlobalFlag, HumanTask, OAuthToken, OutboundEmail,
                           PortalSession, Posting, Resume, Run, User, utcnow)
from app.core import brief as brief_mod, insights
from app.core.profile_schema import Profile
from app.db.models import EmailEvent as _EE, ProfileFact as _PF
from app.inbox import outbound
from app.pipeline import digest
from app.db.session import get_db
from app.llm import router as llm_router
from app.pipeline.cycle import run_cycle
from app.core.answers import pattern_of
from app.db.models import ProfileFact

router = APIRouter(prefix="/api", tags=["runs"])
_running: dict[int, asyncio.Task] = {}


def _ser_run(r: Run) -> dict:
    return {"id": r.id, "trigger": r.trigger, "status": r.status, "started_at": r.started_at, "ended_at": r.ended_at,
            "counts": r.counts, "report": r.report}


@router.get("/runs")
def list_runs(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Run).where(Run.user_id == user.id).order_by(Run.id.desc()).limit(30)).all()
    return [_ser_run(r) for r in rows]


def _start(user_id: int, max_applications: int | None = None) -> None:
    t = _running.get(user_id)
    if t and not t.done():
        raise HTTPException(409, "a run is already in progress")
    if BROWSER_LOCK.locked():
        raise HTTPException(409, "the agent browser is busy (another run or a remote session)")
    _running[user_id] = asyncio.create_task(run_cycle(user_id, trigger="manual", max_applications=max_applications))


@router.post("/runs")
async def start_run(max_applications: int | None = None, user: User = Depends(current_user)):
    _start(user.id, max_applications)
    return {"started": True}


@router.get("/runs/{rid}")
def get_run(rid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    r = db.get(Run, rid)
    if not r or r.user_id != user.id:
        raise HTTPException(404)
    log = ""
    try:
        log = open(r.log_path, encoding="utf-8").read()[-20000:] if r.log_path else ""
    except OSError:
        pass
    return {**_ser_run(r), "log": log, "running": rid == max((x.id for x in [r]), default=0) and r.status == "running"}


def _ser_app(a: Application) -> dict:
    p = a.posting
    return {"id": a.id, "status": a.status, "score": a.score, "why": a.why, "breakdown": a.breakdown,
            "notes": a.notes, "answers": a.answers, "evidence": a.evidence, "history": a.history,
            "applied_at": a.applied_at, "updated_at": a.updated_at, "mode_at_submit": a.mode_at_submit,
            "submission": a.submission or {}, "contact_emails": p.contact_emails or [], "brief": a.brief or {},
            "agency": bool((p.raw or {}).get("agency")),
            "posting": {"id": p.id, "source": p.source, "url": p.url, "company": p.company, "title": p.title,
                        "location": p.location, "salary": p.salary, "experience": p.experience, "posted": p.posted,
                        "easy_apply": p.easy_apply, "apply_url": p.apply_url,
                        "description": (p.description or "")[:4000]}}


@router.get("/applications")
def list_apps(status: str | None = None, q: str | None = None, limit: int = 300,
              user: User = Depends(current_user), db: Session = Depends(get_db)):
    stmt = select(Application).join(Posting).where(Application.user_id == user.id)
    if status:
        stmt = stmt.where(Application.status.in_(status.split(",")))
    if q:
        like = f"%{q}%"
        stmt = stmt.where((Posting.company.ilike(like)) | (Posting.title.ilike(like)))
    rows = db.scalars(stmt.order_by(Application.updated_at.desc()).limit(min(limit, 1000))).all()
    return [_ser_app(a) for a in rows]


class StatusIn(BaseModel):
    status: str
    note: str = ""


@router.post("/applications/{aid}/status")
def set_status(aid: int, body: StatusIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    a = db.get(Application, aid)
    if not a or a.user_id != user.id:
        raise HTTPException(404)
    if body.status not in STATUSES:
        raise HTTPException(400, f"unknown status {body.status}")
    # A person is correcting the record: any direction is allowed (the automated paths stay one-way).
    a.move(body.status, f"manual: {body.note}".strip(": "), force=True)
    db.commit()
    return _ser_app(a)


@router.get("/applications/{aid}/evidence/{idx}")
def evidence(aid: int, idx: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    a = db.get(Application, aid)
    if not a or a.user_id != user.id or idx >= len(a.evidence or []):
        raise HTTPException(404)
    return FileResponse(a.evidence[idx], media_type="image/png")


@router.get("/tasks")
def tasks(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(HumanTask).where(HumanTask.user_id == user.id, HumanTask.resolved.is_(False))
                      .order_by(HumanTask.id.desc())).all()
    return [{"id": t.id, "kind": t.kind, "title": t.title, "payload": t.payload, "application_id": t.application_id,
             "created_at": t.created_at} for t in rows]


class Resolve(BaseModel):
    answer: str | None = None      # question
    approve: bool | None = None    # review
    done: bool | None = None       # login / captcha / setup / manual apply


@router.post("/tasks/{tid}/resolve")
def resolve(tid: int, body: Resolve, user: User = Depends(current_user), db: Session = Depends(get_db)):
    t = db.get(HumanTask, tid)
    if not t or t.user_id != user.id:
        raise HTTPException(404)
    app = db.get(Application, t.application_id) if t.application_id else None
    if t.kind == "question" and body.answer:
        db.add(ProfileFact(user_id=user.id, question=t.title, pattern=pattern_of(t.title), answer=body.answer.strip()))
        t.resolution = {"answer": body.answer}
        if app:
            app.move("shortlisted", "question answered; will retry")
    elif t.kind == "review":
        if body.approve and app:
            t.resolution = _approve(db, user, t, app)
        elif body.done and app and (t.payload or {}).get("url") and "manual" in t.title.lower():
            app.move("applied", "applied manually by user")
            t.resolution = {"manual": True}
        elif (t.payload or {}).get("email"):
            # Declining an e-mail only drops that draft; the application itself stands.
            rec = db.get(OutboundEmail, (t.payload["email"].get("outbound_id") or 0))
            if rec:
                rec.status, rec.error = "skipped", "declined by user"
            if app:
                app.move(app.status, f"e-mail to {t.payload['email'].get('to', '')} declined")
            t.resolution = {"approve": False}
        else:
            if app:
                app.move("skipped", "declined by user")
            t.resolution = {"approve": False}
    else:
        t.resolution = {"done": True}
        if app and t.kind == "captcha":
            app.move("shortlisted", "captcha cleared; will retry")
    t.resolved, t.resolved_at = True, utcnow()
    db.commit()
    return {"ok": True}


def _approve(db: Session, user: User, t: HumanTask, app: Application) -> dict:
    """Approve one review task. Form approvals are queued for the next run; e-mail
    approvals are sent right now from the user's own account."""
    email = (t.payload or {}).get("email")
    if not email:
        app.answers = {**(app.answers or {}), "_approved": True}
        app.move("shortlisted", "approved by user; will submit next run")
        return {"approve": True}
    rec = db.get(OutboundEmail, email.get("outbound_id") or 0)
    cfg = outbound.resolve_sender(db, user.id, user.name)
    if not rec:
        return {"approve": True, "error": "draft no longer exists"}
    if cfg:
        resume = db.scalar(select(Resume).where(Resume.user_id == user.id, Resume.is_primary.is_(True))) or \
            db.scalar(select(Resume).where(Resume.user_id == user.id).order_by(Resume.id.desc()))
        ok = outbound.deliver(rec, cfg, resume.path if resume else None)
    else:
        ok, rec.status, rec.error = False, "failed", "no e-mail account configured"
    what = {"follow_up": "follow-up", "manual": "e-mail"}.get(rec.kind or "application", "application")
    app.move("applied" if ok else app.status, f"e-mailed {what} to {rec.to_addr}" if ok else f"e-mail failed: {rec.error}")
    app.submission = {**(app.submission or {}), "email": {**((app.submission or {}).get("email") or {}),
                                                         "status": rec.status, "error": rec.error}}
    return {"approve": True, "sent": ok, "error": rec.error}


class ApproveAll(BaseModel):
    run: bool = False  # also start a run so approved forms go out now


@router.post("/tasks/approve-all")
async def approve_all(body: ApproveAll, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Approve every pending application review at once (forms and e-mails). Manual-apply
    hand-offs are left alone: only a human can do those."""
    rows = db.scalars(select(HumanTask).where(HumanTask.user_id == user.id, HumanTask.kind == "review",
                                              HumanTask.resolved.is_(False))).all()
    n, sent, errors = 0, 0, []
    for t in rows:
        if "manual" in t.title.lower() or not t.application_id:
            continue
        app = db.get(Application, t.application_id)
        if not app:
            continue
        res = _approve(db, user, t, app)
        t.resolved, t.resolved_at, t.resolution = True, utcnow(), res
        n += 1
        sent += 1 if res.get("sent") else 0
        if res.get("error"):
            errors.append(f"{app.posting.company}: {res['error']}")
    db.commit()
    started = False
    if body.run and n:
        try:
            _start(user.id)
            started = True
        except HTTPException:
            started = False
    return {"approved": n, "emails_sent": sent, "errors": errors, "run_started": started}


@router.post("/applications/{aid}/brief")
async def make_brief(aid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Generate (or regenerate) the interview brief for one application."""
    a = db.get(Application, aid)
    if not a or a.user_id != user.id:
        raise HTTPException(404)
    prof = Profile.model_validate(user.profile.data or {})
    facts = [(r.pattern, r.answer) for r in db.scalars(select(_PF).where(_PF.user_id == user.id)).all()]
    mails = db.scalars(select(_EE).where(_EE.application_id == a.id).order_by(_EE.id.desc()).limit(5)).all()
    thread = "\n".join(f"{m.received_at.date() if m.received_at else ''} {m.subject}: {m.summary}" for m in mails)
    a.brief = await brief_mod.build(prof, facts, a.posting.company, a.posting.title, a.posting.description, thread)
    db.commit()
    return a.brief


@router.get("/insights")
def get_insights(user: User = Depends(current_user), db: Session = Depends(get_db)):
    prof = Profile.model_validate(user.profile.data or {})
    rows = db.scalars(select(Application).join(Posting).where(Application.user_id == user.id)).all()
    return insights.compute([{"id": a.id, "score": a.score, "status": a.status, "history": a.history or [],
                              "source": a.posting.source, "title": a.posting.title} for a in rows],
                            prof.submission.score_threshold)


class ThresholdIn(BaseModel):
    threshold: int


@router.post("/insights/threshold")
def set_threshold(body: ThresholdIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    prof = Profile.model_validate(user.profile.data or {})
    prof.submission.score_threshold = max(0, min(100, body.threshold))
    user.profile.data = prof.model_dump()
    db.commit()
    return {"score_threshold": prof.submission.score_threshold}


@router.get("/digest/preview")
def digest_preview(user: User = Depends(current_user), db: Session = Depends(get_db)):
    subject, body = digest.build_digest(db, user)
    return {"subject": subject, "body": body}


@router.post("/digest/send")
async def digest_send(user: User = Depends(current_user), db: Session = Depends(get_db)):
    ok = await digest.send_digest(db, user)
    if not ok:
        raise HTTPException(400, "no sending account or e-mail address; connect Gmail with sending or add SMTP")
    return {"sent": True}


@router.get("/emails")
def emails(application_id: int | None = None, limit: int = 200, user: User = Depends(current_user),
           db: Session = Depends(get_db)):
    """The outbound e-mail log: every draft, what happened to it, and when."""
    stmt = select(OutboundEmail).where(OutboundEmail.user_id == user.id)
    if application_id:
        stmt = stmt.where(OutboundEmail.application_id == application_id)
    rows = db.scalars(stmt.order_by(OutboundEmail.id.desc()).limit(min(limit, 1000))).all()
    return [{"id": r.id, "application_id": r.application_id, "to": r.to_addr, "subject": r.subject, "body": r.body,
             "resume": r.resume_name, "status": r.status, "error": r.error, "message_id": r.message_id,
             "kind": r.kind or "application", "thread_id": r.thread_id or "",
             "created_at": r.created_at, "sent_at": r.sent_at} for r in rows]


@router.get("/summary")
async def summary(user: User = Depends(current_user), db: Session = Depends(get_db)):
    counts = {s: n for s, n in db.execute(select(Application.status, func.count(Application.id))
                                          .where(Application.user_id == user.id).group_by(Application.status)).all()}
    since = datetime.now(timezone.utc) - timedelta(hours=24)
    today = db.scalar(select(func.count(Application.id)).where(Application.user_id == user.id,
                                                               Application.status.in_(("applied", "incomplete")),
                                                               Application.applied_at >= since)) or 0
    open_tasks = db.scalar(select(func.count(HumanTask.id)).where(HumanTask.user_id == user.id,
                                                                  HumanTask.resolved.is_(False))) or 0
    last = db.scalar(select(Run).where(Run.user_id == user.id).order_by(Run.id.desc()))
    gmail = db.scalar(select(OAuthToken).where(OAuthToken.user_id == user.id, OAuthToken.provider == "gmail"))
    unmatched = db.scalar(select(func.count(EmailEvent.id)).where(
        EmailEvent.user_id == user.id, EmailEvent.application_id.is_(None),
        EmailEvent.bucket.in_(("rejection", "interview", "screening", "offer")))) or 0
    needs_reply = db.scalars(select(EmailEvent).where(EmailEvent.user_id == user.id, EmailEvent.needs_reply.is_(True))
                             .order_by(EmailEvent.id.desc()).limit(10)).all()
    portals = db.scalars(select(PortalSession).where(PortalSession.user_id == user.id)).all()
    flag = db.get(GlobalFlag, "paused")
    next_run = None
    try:
        from app.worker.scheduler import scheduler as _sched
        job = _sched.get_job("daily")
        next_run = job.next_run_time if job else None
    except Exception:
        next_run = None
    return {"counts": counts, "applied_last_24h": today, "open_tasks": open_tasks, "next_run": next_run,
            "last_run": _ser_run(last) if last else None, "running": user.id in _running and not _running[user.id].done(),
            "gmail": {"connected": bool(gmail), "account": gmail.account_email if gmail else "",
                      "last_sync": gmail.last_sync if gmail else None, "unmatched": unmatched,
                      "needs_reply": [{"id": e.id, "subject": e.subject, "sender": e.sender, "summary": e.summary,
                                       "bucket": e.bucket, "received_at": e.received_at,
                                       "link": f"https://mail.google.com/mail/?authuser={gmail.account_email}#all/{e.message_id}" if gmail else ""}
                                      for e in needs_reply]},
            "portals": {p.portal: p.status for p in portals},
            "global_paused": bool(flag and flag.value == "1"), "user_paused": user.paused,
            "llm": await llm_router.health()}


@router.get("/stats")
def stats(days: int = 14, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Real numbers for the dashboard: per-day discovered/applied, the funnel, and the score spread."""
    days = max(7, min(days, 60))
    since = datetime.now(timezone.utc) - timedelta(days=days)
    rows = db.scalars(select(Application).join(Posting).where(Application.user_id == user.id,
                                                              Application.updated_at >= since)).all()
    by_day: dict[str, dict] = {}
    for i in range(days):
        d = (datetime.now(timezone.utc) - timedelta(days=days - 1 - i)).date().isoformat()
        by_day[d] = {"day": d, "discovered": 0, "applied": 0}
    for a in rows:
        for h in a.history or []:
            day = (h.get("at") or "")[:10]
            if day in by_day:
                if h.get("status") == "discovered":
                    by_day[day]["discovered"] += 1
                elif h.get("status") == "applied" and h is next((x for x in a.history if x.get("status") == "applied"), None):
                    by_day[day]["applied"] += 1
    all_apps = db.scalars(select(Application).where(Application.user_id == user.id)).all()
    funnel = {"discovered": len(all_apps), "shortlisted": 0, "applied": 0, "screening": 0, "interviewing": 0, "offer": 0, "rejected": 0}
    order = {"discovered": 0, "shortlisted": 1, "applying": 1, "needs_human": 1, "applied": 2, "incomplete": 2,
             "screening": 3, "interviewing": 4, "offer": 5}
    for a in all_apps:
        seen = {h.get("status") for h in a.history or []} | {a.status}
        if seen & {"shortlisted", "applying", "needs_human", "applied", "incomplete", "screening", "interviewing", "offer"}:
            funnel["shortlisted"] += 1
        if seen & {"applied", "incomplete", "screening", "interviewing", "offer"}:
            funnel["applied"] += 1
        if seen & {"screening", "interviewing", "offer"}:
            funnel["screening"] += 1
        if seen & {"interviewing", "offer"}:
            funnel["interviewing"] += 1
        if "offer" in seen:
            funnel["offer"] += 1
        if a.status == "rejected":
            funnel["rejected"] += 1
    buckets = {"0-39": 0, "40-59": 0, "60-79": 0, "80-100": 0}
    for a in all_apps:
        if a.score is None:
            continue
        s = a.score
        buckets["0-39" if s < 40 else "40-59" if s < 60 else "60-79" if s < 80 else "80-100"] += 1
    by_source: dict[str, int] = {}
    for a in all_apps:
        if a.status in ("applied", "screening", "interviewing", "offer", "rejected", "incomplete"):
            by_source[a.posting.source] = by_source.get(a.posting.source, 0) + 1
    return {"days": list(by_day.values()), "funnel": funnel, "scores": buckets, "applied_by_source": by_source,
            "order": order}


@router.get("/activity")
def activity(limit: int = 40, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """What the agent (and the user) did recently, newest first: status moves, e-mails, runs."""
    events: list[dict] = []
    apps = db.scalars(select(Application).join(Posting).where(Application.user_id == user.id)
                      .order_by(Application.updated_at.desc()).limit(120)).all()
    for a in apps:
        for h in (a.history or [])[-6:]:
            if h.get("status") == "discovered":
                continue
            events.append({"at": h.get("at"), "kind": "status", "status": h.get("status"), "note": h.get("note", ""),
                           "application_id": a.id, "company": a.posting.company, "title": a.posting.title})
    for m in db.scalars(select(OutboundEmail).where(OutboundEmail.user_id == user.id).order_by(OutboundEmail.id.desc()).limit(30)).all():
        app = db.get(Application, m.application_id) if m.application_id else None
        events.append({"at": (m.sent_at or m.created_at).isoformat(timespec="seconds") if (m.sent_at or m.created_at) else None,
                       "kind": "email", "status": m.status, "email_kind": m.kind or "application", "to": m.to_addr,
                       "application_id": m.application_id, "company": app.posting.company if app else "",
                       "title": app.posting.title if app else ""})
    for r in db.scalars(select(Run).where(Run.user_id == user.id).order_by(Run.id.desc()).limit(10)).all():
        events.append({"at": (r.ended_at or r.started_at).isoformat(timespec="seconds"), "kind": "run", "status": r.status,
                       "run_id": r.id, "trigger": r.trigger, "counts": r.counts or {}})
    events = [e for e in events if e.get("at")]
    events.sort(key=lambda e: e["at"], reverse=True)
    return events[:limit]


@router.get("/admin/flags")
def flags(_: User = Depends(admin_user), db: Session = Depends(get_db)):
    return {f.key: f.value for f in db.scalars(select(GlobalFlag)).all()}


class FlagIn(BaseModel):
    key: str
    value: str


@router.post("/admin/flags")
def set_flag(body: FlagIn, _: User = Depends(admin_user), db: Session = Depends(get_db)):
    f = db.get(GlobalFlag, body.key) or GlobalFlag(key=body.key)
    f.value = body.value
    db.add(f)
    db.commit()
    return {body.key: body.value}


@router.get("/admin/users")
def users(_: User = Depends(admin_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(User).order_by(User.id)).all()
    return [{"id": u.id, "email": u.email, "name": u.name, "paused": u.paused, "is_admin": u.is_admin,
             "created_at": u.created_at} for u in rows]
