from __future__ import annotations

import logging
import secrets
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.db.models import OAuthToken, User
from app.db.session import SessionLocal, get_db
from app.inbox import gmail_oauth
from app.core.profile_schema import Profile
from app.db.models import ProfileFact
from app.pipeline.followup import mail_cycle
from app.pipeline.track import triage_inbox

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/gmail", tags=["gmail"])
_states: dict[str, tuple[int, list[str], str]] = {}  # state -> (user id, scopes, PKCE verifier)


@router.get("/status")
def status(user: User = Depends(current_user), db: Session = Depends(get_db)):
    tok = db.scalar(select(OAuthToken).where(OAuthToken.user_id == user.id, OAuthToken.provider == "gmail"))
    return {"configured": gmail_oauth.configured(), "connected": bool(tok),
            "account": tok.account_email if tok else "", "last_sync": tok.last_sync if tok else None,
            "can_send": bool(tok) and gmail_oauth.can_send(tok.encrypted),
            "can_calendar": bool(tok) and gmail_oauth.has_scope(tok.encrypted, gmail_oauth.CAL_SCOPE)}


@router.post("/connect")
def connect(send: bool = False, calendar: bool = False, user: User = Depends(current_user)):
    """`send=true` adds gmail.send (application e-mails); `calendar=true` adds calendar.events (interview slots)."""
    if not gmail_oauth.configured():
        raise HTTPException(400, "GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET not configured on the server")
    state = secrets.token_urlsafe(24)
    scopes = gmail_oauth.scopes_for(send, calendar)
    url, verifier = gmail_oauth.auth_url(state, scopes)
    _states[state] = (user.id, scopes, verifier)
    return {"url": url}


def _fail(reason: str) -> RedirectResponse:
    log.error("gmail oauth callback failed: %s", reason)
    return RedirectResponse(f"/settings?gmail=error&reason={quote(reason[:300])}")


@router.get("/callback")
def callback(state: str = "", code: str = "", error: str = ""):
    """Google lands here. Every failure is shown on the Settings page, never a bare 500."""
    if error:
        _states.pop(state, None)
        return _fail(f"Google returned {error}")
    entry = _states.pop(state, None)
    if entry is None:
        return _fail("login session expired or the server restarted mid-way; click Connect Gmail again")
    uid, scopes, verifier = entry
    try:
        creds = gmail_oauth.exchange(code, state, scopes, verifier)
    except Exception as e:
        log.exception("gmail token exchange failed")
        return _fail(f"token exchange failed: {type(e).__name__}: {str(e)[:200]}")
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
    except Exception as e:
        log.exception("gmail token store failed")
        return _fail(f"could not store the token: {type(e).__name__}: {str(e)[:200]}")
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
    """Sync now: classify inbound mail, recognise your own recruiter mail, send due follow-ups."""
    lines: list[str] = []
    out = {"inbox": await triage_inbox(db, user.id, lines.append)}
    db.commit()
    prof = Profile.model_validate(user.profile.data or {})
    facts = [(r.pattern, r.answer) for r in db.scalars(select(ProfileFact).where(ProfileFact.user_id == user.id)).all()]
    out["mail"] = await mail_cycle(db, user.id, prof, facts, prof.submission.mode, lines.append)
    db.commit()
    from app.notify import telegram
    try:
        out["telegram_pushed"] = await telegram.notify_pending_tasks(db, user)
    except Exception:
        pass
    return out
