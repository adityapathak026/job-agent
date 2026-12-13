import json

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db.models import Base, OAuthToken, User
from app.inbox import gmail_oauth, outbound


def _db():
    eng = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(eng)
    db = Session(eng)
    u = User(email="a@example.com", password_hash="x", name="A")
    db.add(u); db.flush()
    return db, u


def _gmail_token(scopes):
    return gmail_oauth.encrypt(json.dumps({"token": "t", "refresh_token": "r", "client_id": "c", "client_secret": "s",
                                           "token_uri": "https://oauth2.googleapis.com/token", "scopes": scopes}))


def test_gmail_with_send_scope_is_preferred_over_smtp():
    db, u = _db()
    db.add(OAuthToken(user_id=u.id, provider="gmail", encrypted=_gmail_token([gmail_oauth.READ_SCOPE, gmail_oauth.SEND_SCOPE]),
                      account_email="me@gmail.com"))
    outbound.save_config(db, u.id, outbound.SmtpConfig("smtp.x", 587, "me@x.com", "pw"))
    db.flush()
    s = outbound.resolve_sender(db, u.id, "A")
    assert isinstance(s, outbound.GmailSender) and s.sender == "me@gmail.com"


def test_readonly_gmail_falls_back_to_smtp():
    db, u = _db()
    db.add(OAuthToken(user_id=u.id, provider="gmail", encrypted=_gmail_token([gmail_oauth.READ_SCOPE]), account_email="me@gmail.com"))
    outbound.save_config(db, u.id, outbound.SmtpConfig("smtp.x", 587, "me@x.com", "pw"))
    db.flush()
    s = outbound.resolve_sender(db, u.id, "A")
    assert isinstance(s, outbound.SmtpConfig) and s.sender == "me@x.com"


def test_readonly_gmail_alone_means_no_sender():
    db, u = _db()
    db.add(OAuthToken(user_id=u.id, provider="gmail", encrypted=_gmail_token([gmail_oauth.READ_SCOPE]), account_email="me@gmail.com"))
    db.flush()
    assert outbound.resolve_sender(db, u.id) is None


def test_message_carries_attachment_and_headers(tmp_path):
    pdf = tmp_path / "cv.pdf"
    pdf.write_bytes(b"%PDF-1.4 test")
    tok = OAuthToken(user_id=1, provider="gmail", encrypted="", account_email="me@gmail.com")
    msg = outbound.build_message(outbound.GmailSender(tok=tok, from_addr="me@gmail.com", from_name="Asha"), "hr@acme.com",
                                 "Frontend — Asha", "Hello", str(pdf))
    assert msg["From"] == "Asha <me@gmail.com>" and msg["To"] == "hr@acme.com"
    parts = list(msg.iter_attachments())
    assert len(parts) == 1 and parts[0].get_filename() == "cv.pdf" and parts[0].get_content_type() == "application/pdf"
