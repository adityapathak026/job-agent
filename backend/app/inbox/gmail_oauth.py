"""Gmail read-only OAuth. Tokens are encrypted at rest with a server key; the agent
never sends mail."""

from __future__ import annotations

import base64
import hashlib
import json

from cryptography.fernet import Fernet
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow

from app.config import settings

SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]


def _fernet() -> Fernet:
    key = settings.encryption_key
    if not key:
        # Dev fallback: derive from the JWT secret. Set ENCRYPTION_KEY in production.
        key = base64.urlsafe_b64encode(hashlib.sha256(settings.secret_key.encode()).digest()).decode()
    return Fernet(key.encode() if isinstance(key, str) else key)


def encrypt(creds_json: str) -> str:
    return _fernet().encrypt(creds_json.encode()).decode()


def decrypt(token: str) -> str:
    return _fernet().decrypt(token.encode()).decode()


def configured() -> bool:
    return bool(settings.google_client_id and settings.google_client_secret)


def _flow(state: str | None = None) -> Flow:
    cfg = {"web": {"client_id": settings.google_client_id, "client_secret": settings.google_client_secret,
                   "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                   "token_uri": "https://oauth2.googleapis.com/token",
                   "redirect_uris": [f"{settings.base_url}/api/gmail/callback"]}}
    flow = Flow.from_client_config(cfg, scopes=SCOPES, state=state)
    flow.redirect_uri = f"{settings.base_url}/api/gmail/callback"
    return flow


def auth_url(state: str) -> str:
    url, _ = _flow(state).authorization_url(access_type="offline", include_granted_scopes="true", prompt="consent")
    return url


def exchange(code: str, state: str) -> Credentials:
    flow = _flow(state)
    flow.fetch_token(code=code)
    return flow.credentials


def creds_from_token(encrypted: str) -> Credentials:
    data = json.loads(decrypt(encrypted))
    return Credentials.from_authorized_user_info(data, SCOPES)


def creds_to_encrypted(creds: Credentials) -> str:
    return encrypt(creds.to_json())
