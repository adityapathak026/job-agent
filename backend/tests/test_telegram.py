from datetime import timedelta
from types import SimpleNamespace

from app.db.models import HumanTask, User, utcnow
from app.notify import telegram


def _task(kind, title, payload=None, tid=7):
    t = HumanTask(user_id=1, kind=kind, title=title, payload=payload or {}, application_id=42)
    t.id = tid
    return t


def _app():
    return SimpleNamespace(id=42, score=81, posting=SimpleNamespace(company="Acme", title="Frontend Engineer"))


def test_task_message_has_buttons_and_deep_link_per_kind():
    text, rows = telegram.task_message(_task("review", "Approve application: Acme — Frontend Engineer", {"answers": {"Notice": "30", "_approved": True}}), _app())
    assert "Approval needed" in text and "Acme" in text and "match 81" in text and "/pipeline?open=42" in text
    assert rows == [[{"text": "✅ Approve", "callback_data": "approve:7"}, {"text": "✖ Skip", "callback_data": "skip:7"}]]
    assert "_approved" not in text

    text, rows = telegram.task_message(_task("review", "Approve follow-up #1: Acme — Frontend", {"email": {"to": "hr@acme.com", "subject": "Re: x", "body": "Hello"}}), _app())
    assert "hr@acme.com" in text and rows[0][0]["text"] == "✅ Send e-mail"

    text, rows = telegram.task_message(_task("review", "manual apply (company site)", {"url": "https://x.example/jobs/1"}), _app())
    assert rows[0][0]["callback_data"] == "done:7" and "posting" in text

    text, rows = telegram.task_message(_task("question", "Years with React?", {"options": ["1", "2", "3"]}), _app())
    assert "Reply to this message" in text and "options: 1, 2, 3" in text and rows == []

    text, rows = telegram.task_message(_task("login", "Log in to shine", {"portal": "shine"}), None)
    assert rows == [[{"text": "Done", "callback_data": "done:7"}]] and "/tasks?focus=7" in text


def test_html_is_escaped_in_messages():
    text, _ = telegram.task_message(_task("question", "<script>alert(1)</script> & co"), None)
    assert "<script>" not in text and "&lt;script&gt;" in text and "&amp;" in text


def test_link_codes_expire_and_bind_one_chat_per_user():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.db.models import Base
    eng = create_engine("sqlite:///:memory:"); Base.metadata.create_all(eng); db = Session(eng)
    a, b = User(email="a@x", password_hash="x"), User(email="b@x", password_hash="x")
    db.add_all([a, b]); db.flush()
    code = telegram.new_link_code(a)
    assert telegram._link_by_code(db, "wrong", "111", "u") is None
    assert telegram._link_by_code(db, code, "111", "alice") is a and a.telegram_chat_id == "111" and a.telegram_link_code == ""
    code_b = telegram.new_link_code(b)
    assert telegram._link_by_code(db, code_b, "111", "alice") is b   # chat moves to b
    assert a.telegram_chat_id == "" and b.telegram_chat_id == "111"
    code2 = telegram.new_link_code(a)
    a.telegram_link_expires = utcnow() - timedelta(minutes=1)
    assert telegram._link_by_code(db, code2, "222", "alice") is None
