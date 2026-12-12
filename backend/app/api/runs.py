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
from app.db.models import (Application, EmailEvent, GlobalFlag, HumanTask, OAuthToken, PortalSession, Posting, Run,
                           User, utcnow)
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


@router.post("/runs")
async def start_run(max_applications: int | None = None, user: User = Depends(current_user)):
    t = _running.get(user.id)
    if t and not t.done():
        raise HTTPException(409, "a run is already in progress")
    if BROWSER_LOCK.locked():
        raise HTTPException(409, "the agent browser is busy (another run or a remote session)")
    _running[user.id] = asyncio.create_task(run_cycle(user.id, trigger="manual", max_applications=max_applications))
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
    a.move(body.status, f"manual: {body.note}".strip(": "))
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
            app.answers = {**(app.answers or {}), "_approved": True}
            app.move("shortlisted", "approved by user; will submit next run")
            t.resolution = {"approve": True}
        elif body.done and app and (t.payload or {}).get("url") and "manual" in t.title.lower():
            app.move("applied", "applied manually by user")
            t.resolution = {"manual": True}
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
    return {"counts": counts, "applied_last_24h": today, "open_tasks": open_tasks,
            "last_run": _ser_run(last) if last else None, "running": user.id in _running and not _running[user.id].done(),
            "gmail": {"connected": bool(gmail), "account": gmail.account_email if gmail else "",
                      "last_sync": gmail.last_sync if gmail else None, "unmatched": unmatched,
                      "needs_reply": [{"id": e.id, "subject": e.subject, "sender": e.sender, "summary": e.summary,
                                       "bucket": e.bucket} for e in needs_reply]},
            "portals": {p.portal: p.status for p in portals},
            "global_paused": bool(flag and flag.value == "1"), "user_paused": user.paused,
            "llm": await llm_router.health()}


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
