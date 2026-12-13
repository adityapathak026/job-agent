"""The user's own outgoing mailbox (SMTP + app password) for recruiter e-mails.
Credentials are encrypted at rest and never returned by the API."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.db.models import User
from app.db.session import get_db
from app.inbox import outbound

router = APIRouter(prefix="/api/email", tags=["email"])


@router.get("/account")
def account(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """How application e-mails will go out: Gmail OAuth (preferred when granted) or SMTP."""
    active = outbound.resolve_sender(db, user.id, user.name)
    cfg = outbound.load_config(db, user.id)
    return {"configured": active is not None,
            "via": "gmail" if isinstance(active, outbound.GmailSender) else ("smtp" if active else ""),
            "from_addr": active.sender if active else "",
            "smtp": {"host": cfg.host, "port": cfg.port, "username": cfg.username, "from_name": cfg.from_name} if cfg else None}


class AccountIn(BaseModel):
    host: str
    port: int = 587
    username: str
    password: str
    from_name: str = ""
    from_addr: str = ""


@router.post("/account")
async def save_account(body: AccountIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Verify the login against the server before storing anything."""
    cfg = outbound.SmtpConfig(host=body.host.strip(), port=int(body.port), username=body.username.strip(),
                              password=body.password, from_name=body.from_name.strip(), from_addr=body.from_addr.strip())
    if not cfg.host or not cfg.username or not cfg.password:
        raise HTTPException(400, "host, username and password are required")
    try:
        await asyncio.to_thread(outbound.test_login, cfg)
    except Exception as e:
        raise HTTPException(400, f"SMTP login failed: {type(e).__name__}: {str(e)[:200]}")
    outbound.save_config(db, user.id, cfg)
    db.commit()
    return {"configured": True, "from_addr": cfg.sender}


@router.delete("/account")
def delete_account(user: User = Depends(current_user), db: Session = Depends(get_db)):
    outbound.delete_config(db, user.id)
    db.commit()
    return {"configured": False}
