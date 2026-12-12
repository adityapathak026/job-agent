from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel, EmailStr
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import current_user, hash_password, make_token, verify_password
from app.db.models import Profile as ProfileRow, User
from app.db.session import get_db

router = APIRouter(prefix="/api/auth", tags=["auth"])


class Register(BaseModel):
    email: EmailStr
    password: str
    name: str = ""


@router.post("/register")
def register(body: Register, db: Session = Depends(get_db)):
    if db.scalar(select(User).where(User.email == body.email.lower())):
        raise HTTPException(400, "email already registered")
    if len(body.password) < 8:
        raise HTTPException(400, "password must be at least 8 characters")
    first = (db.scalar(select(func.count(User.id))) or 0) == 0
    user = User(email=body.email.lower(), password_hash=hash_password(body.password), name=body.name, is_admin=first)
    db.add(user)
    db.flush()
    db.add(ProfileRow(user_id=user.id, data={}))
    db.commit()
    return {"access_token": make_token(user), "token_type": "bearer", "is_admin": first}


@router.post("/login")
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == form.username.lower()))
    if not user or not verify_password(form.password, user.password_hash):
        raise HTTPException(401, "bad credentials")
    return {"access_token": make_token(user), "token_type": "bearer", "is_admin": user.is_admin}


@router.get("/me")
def me(user: User = Depends(current_user)):
    return {"id": user.id, "email": user.email, "name": user.name, "is_admin": user.is_admin,
            "paused": user.paused, "pause_reason": user.pause_reason}
