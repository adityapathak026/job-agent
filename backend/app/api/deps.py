from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, WebSocket, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy.orm import Session

from app.config import settings
from app.db.models import User
from app.db.session import SessionLocal, get_db

pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2 = OAuth2PasswordBearer(tokenUrl="/api/auth/login")
ALG = "HS256"


def hash_password(p: str) -> str:
    return pwd.hash(p[:72])


def verify_password(p: str, h: str) -> bool:
    return pwd.verify(p[:72], h)


def make_token(user: User) -> str:
    exp = datetime.now(timezone.utc) + timedelta(minutes=settings.access_token_minutes)
    return jwt.encode({"sub": str(user.id), "exp": exp}, settings.secret_key, algorithm=ALG)


def _user_from_token(token: str, db: Session) -> User:
    try:
        uid = int(jwt.decode(token, settings.secret_key, algorithms=[ALG])["sub"])
    except (JWTError, KeyError, ValueError):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid token")
    user = db.get(User, uid)
    if not user:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "user not found")
    return user


def current_user(token: str = Depends(oauth2), db: Session = Depends(get_db)) -> User:
    return _user_from_token(token, db)


def admin_user(user: User = Depends(current_user)) -> User:
    if not user.is_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "admin only")
    return user


def ws_user(ws: WebSocket) -> User | None:
    token = ws.query_params.get("token", "")
    db = SessionLocal()
    try:
        return _user_from_token(token, db)
    except HTTPException:
        return None
    finally:
        db.close()
