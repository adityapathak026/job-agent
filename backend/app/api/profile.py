from __future__ import annotations

import re
import shutil
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.config import settings
from app.core import resume as resume_mod
from app.core.answers import pattern_of
from app.core.profile_schema import Profile
from app.db.models import ProfileFact, Resume, User
from app.db.session import get_db

router = APIRouter(prefix="/api", tags=["profile"])


@router.get("/profile")
def get_profile(user: User = Depends(current_user)):
    prof = Profile.model_validate(user.profile.data or {})
    return {"profile": prof.model_dump(), "missing_for_autonomy": prof.ready_for_autonomy()}


@router.put("/profile")
def put_profile(body: dict, user: User = Depends(current_user), db: Session = Depends(get_db)):
    try:
        prof = Profile.model_validate(body)
    except Exception as e:
        raise HTTPException(422, str(e)[:500])
    user.profile.data = prof.model_dump()
    db.commit()
    return {"profile": prof.model_dump(), "missing_for_autonomy": prof.ready_for_autonomy()}


class Pause(BaseModel):
    paused: bool
    reason: str = ""


@router.post("/profile/pause")
def pause(body: Pause, user: User = Depends(current_user), db: Session = Depends(get_db)):
    user.paused, user.pause_reason = body.paused, body.reason
    db.commit()
    return {"paused": user.paused}


@router.get("/profile/facts")
def facts(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(ProfileFact).where(ProfileFact.user_id == user.id).order_by(ProfileFact.id.desc())).all()
    return [{"id": r.id, "question": r.question, "answer": r.answer, "created_at": r.created_at} for r in rows]


class FactIn(BaseModel):
    question: str
    answer: str


@router.post("/profile/facts")
def add_fact(body: FactIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    row = ProfileFact(user_id=user.id, question=body.question.strip(), pattern=pattern_of(body.question),
                      answer=body.answer.strip())
    db.add(row)
    db.commit()
    return {"id": row.id}


@router.delete("/profile/facts/{fid}")
def del_fact(fid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    row = db.get(ProfileFact, fid)
    if row and row.user_id == user.id:
        db.delete(row)
        db.commit()
    return {"ok": True}


@router.get("/resumes")
def list_resumes(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Resume).where(Resume.user_id == user.id).order_by(Resume.id.desc())).all()
    return [{"id": r.id, "filename": r.filename, "is_primary": r.is_primary, "chars": len(r.text or ""),
             "created_at": r.created_at, "focus": r.focus or "", "tailored_for": r.tailored_for,
             "tailoring": r.tailoring or {}} for r in rows]


class ResumeMeta(BaseModel):
    focus: str = ""


@router.patch("/resumes/{rid}")
def update_resume(rid: int, body: ResumeMeta, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """`focus`: comma-separated keywords this version is strongest for; drives routing."""
    row = db.get(Resume, rid)
    if not row or row.user_id != user.id:
        raise HTTPException(404)
    row.focus = body.focus.strip()[:500]
    db.commit()
    return {"id": row.id, "focus": row.focus}


@router.get("/resumes/{rid}/download")
def download_resume(rid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    row = db.get(Resume, rid)
    if not row or row.user_id != user.id or not Path(row.path).exists():
        raise HTTPException(404)
    return FileResponse(row.path, filename=row.filename)


@router.post("/resumes")
async def upload_resume(file: UploadFile, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not re.search(r"\.(pdf|docx|txt)$", file.filename or "", re.I):
        raise HTTPException(400, "upload a PDF, DOCX or TXT")
    safe = re.sub(r"[^A-Za-z0-9._ -]", "_", file.filename)
    dest = settings.user_dir(user.id) / "resumes" / safe
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("wb") as fh:
        shutil.copyfileobj(file.file, fh)
    text = resume_mod.extract_text(str(dest))
    first = not db.scalar(select(Resume).where(Resume.user_id == user.id))
    row = Resume(user_id=user.id, filename=safe, path=str(dest), text=text, is_primary=first)
    db.add(row)
    db.commit()
    return {"id": row.id, "filename": safe, "chars": len(text), "is_primary": row.is_primary,
            "note": None if len(text) >= resume_mod.MIN_CHARS else
            "Could not extract text from this file (likely image-based or subset-encoded fonts). "
            "Fill the profile form manually or upload a text-based PDF."}


@router.post("/resumes/{rid}/parse")
async def parse_resume(rid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Separate from upload because the free LLM tier can take a minute under rate limits."""
    row = db.get(Resume, rid)
    if not row or row.user_id != user.id:
        raise HTTPException(404)
    draft = await resume_mod.parse_resume(row.text or "")
    return {"draft": draft, "degraded": draft is None and len(row.text or "") >= resume_mod.MIN_CHARS}


@router.post("/resumes/{rid}/primary")
def set_primary(rid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Resume).where(Resume.user_id == user.id)).all()
    if not any(r.id == rid for r in rows):
        raise HTTPException(404)
    for r in rows:
        r.is_primary = r.id == rid
    db.commit()
    return {"ok": True}


@router.delete("/resumes/{rid}")
def delete_resume(rid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    row = db.get(Resume, rid)
    if row and row.user_id == user.id:
        Path(row.path).unlink(missing_ok=True)
        db.delete(row)
        db.commit()
    return {"ok": True}
