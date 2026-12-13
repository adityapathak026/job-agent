"""Gmail OAuth. Read-only by default; the user may also grant gmail.send so application
e-mails go out from their own Gmail. Tokens are encrypted at rest with a server key."""

from __future__ import annotations

import base64
import hashlib
import json
import os

from cryptography.fernet import Fernet
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow

from app.config import settings

READ_SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
SEND_SCOPE = "https://www.googleapis.com/auth/gmail.send"
CAL_SCOPE = "https://www.googleapis.com/auth/calendar.events"
SCOPES = [READ_SCOPE]
# Google may return the scopes in a different order or add openid ones; that is not an error.
os.environ.setdefault("OAUTHLIB_RELAX_TOKEN_SCOPE", "1")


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


def _flow(state: str | None = None, scopes: list[str] | None = None, code_verifier: str | None = None) -> Flow:
    cfg = {"web": {"client_id": settings.google_client_id, "client_secret": settings.google_client_secret,
                   "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                   "token_uri": "https://oauth2.googleapis.com/token",
                   "redirect_uris": [f"{settings.base_url}/api/gmail/callback"]}}
    # PKCE: the library generates a code_verifier per Flow instance. The callback builds a
    # fresh instance, so the verifier from the authorization step must be handed back in.
    flow = Flow.from_client_config(cfg, scopes=scopes or SCOPES, state=state, code_verifier=code_verifier,
                                   autogenerate_code_verifier=code_verifier is None)
    flow.redirect_uri = f"{settings.base_url}/api/gmail/callback"
    return flow


def scopes_for(send: bool, calendar: bool = False) -> list[str]:
    out = [READ_SCOPE] + ([SEND_SCOPE] if send else []) + ([CAL_SCOPE] if calendar else [])
    return out


def has_scope(encrypted: str, scope: str) -> bool:
    try:
        return scope in (json.loads(decrypt(encrypted)).get("scopes") or [])
    except Exception:
        return False


def auth_url(state: str, scopes: list[str] | None = None) -> tuple[str, str]:
    """(consent URL, PKCE code_verifier to keep until the callback)."""
    flow = _flow(state, scopes)
    url, _ = flow.authorization_url(access_type="offline", include_granted_scopes="true", prompt="consent")
    return url, flow.code_verifier or ""


def exchange(code: str, state: str, scopes: list[str] | None = None, code_verifier: str | None = None) -> Credentials:
    flow = _flow(state, scopes, code_verifier or None)
    flow.fetch_token(code=code)
    return flow.credentials


def creds_from_token(encrypted: str) -> Credentials:
    data = json.loads(decrypt(encrypted))
    # Use the scopes the user actually granted, not whatever this build asks for by default.
    return Credentials.from_authorized_user_info(data, data.get("scopes") or SCOPES)


def can_send(encrypted: str) -> bool:
    try:
        return SEND_SCOPE in (json.loads(decrypt(encrypted)).get("scopes") or [])
    except Exception:
        return False


def creds_to_encrypted(creds: Credentials) -> str:
    return encrypt(creds.to_json())
