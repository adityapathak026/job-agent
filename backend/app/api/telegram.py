from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.db.models import User
from app.db.session import get_db
from app.notify import telegram

router = APIRouter(prefix="/api/telegram", tags=["telegram"])


@router.get("/status")
async def status(user: User = Depends(current_user)):
    return {"configured": telegram.enabled(), "linked": bool(user.telegram_chat_id), "username": user.telegram_username or "",
            "bot": (await telegram.bot_username()) if telegram.enabled() else ""}


@router.post("/link")
async def link(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """A one-time code; opening the deep link and pressing Start binds this chat to this account."""
    if not telegram.enabled():
        raise HTTPException(400, "TELEGRAM_BOT_TOKEN is not configured on the server")
    code = telegram.new_link_code(user)
    db.commit()
    bot = await telegram.bot_username()
    return {"code": code, "url": f"https://t.me/{bot}?start={code}", "bot": bot, "expires_in_minutes": 15}


@router.post("/unlink")
def unlink(user: User = Depends(current_user), db: Session = Depends(get_db)):
    user.telegram_chat_id, user.telegram_username = "", ""
    db.commit()
    return {"linked": False}


@router.post("/test")
async def test(user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not user.telegram_chat_id:
        raise HTTPException(400, "not linked")
    ok = await telegram.send(db, user, "<b>Job agent</b>\nThis chat is linked. Approvals and questions will arrive here.")
    db.commit()
    if not ok:
        raise HTTPException(400, "Telegram rejected the message; check the server log")
    n = await telegram.notify_pending_tasks(db, user)
    return {"sent": True, "pending_pushed": n}
