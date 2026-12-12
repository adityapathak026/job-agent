from __future__ import annotations

import secrets

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.db.models import OAuthToken, User
from app.db.session import SessionLocal, get_db
from app.inbox import gmail_oauth
from app.pipeline.track import triage_inbox

router = APIRouter(prefix="/api/gmail", tags=["gmail"])
_states: dict[str, int] = {}


@router.get("/status")
def status(user: User = Depends(current_user), db: Session = Depends(get_db)):
    tok = db.scalar(select(OAuthToken).where(OAuthToken.user_id == user.id, OAuthToken.provider == "gmail"))
    return {"configured": gmail_oauth.configured(), "connected": bool(tok),
            "account": tok.account_email if tok else "", "last_sync": tok.last_sync if tok else None}


@router.post("/connect")
def connect(user: User = Depends(current_user)):
    if not gmail_oauth.configured():
        raise HTTPException(400, "GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET not configured on the server")
    state = secrets.token_urlsafe(24)
    _states[state] = user.id
    return {"url": gmail_oauth.auth_url(state)}


@router.get("/callback")
def callback(code: str, state: str):
    uid = _states.pop(state, None)
    if uid is None:
        raise HTTPException(400, "unknown state")
    creds = gmail_oauth.exchange(code, state)
    email = ""
    try:
        from googleapiclient.discovery import build
        email = build("gmail", "v1", credentials=creds, cache_discovery=False).users().getProfile(userId="me").execute().get("emailAddress", "")
    except Exception:
        pass
    db = SessionLocal()
    try:
        tok = db.scalar(select(OAuthToken).where(OAuthToken.user_id == uid, OAuthToken.provider == "gmail")) or \
            OAuthToken(user_id=uid, provider="gmail")
        tok.encrypted = gmail_oauth.creds_to_encrypted(creds)
        tok.account_email = email
        db.add(tok)
        db.commit()
    finally:
        db.close()
    return RedirectResponse("/settings?gmail=connected")


@router.post("/disconnect")
def disconnect(user: User = Depends(current_user), db: Session = Depends(get_db)):
    tok = db.scalar(select(OAuthToken).where(OAuthToken.user_id == user.id, OAuthToken.provider == "gmail"))
    if tok:
        db.delete(tok)
        db.commit()
    return {"ok": True}


@router.post("/triage")
async def triage(user: User = Depends(current_user), db: Session = Depends(get_db)):
    lines: list[str] = []
    out = await triage_inbox(db, user.id, lines.append)
    db.commit()
    return out
