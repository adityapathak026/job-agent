"""Approve-all semantics on a throwaway in-memory database."""
from app.api.runs import _approve
from app.db.models import Application, Base, HumanTask, OutboundEmail, Posting, Profile, User
from sqlalchemy import create_engine
from sqlalchemy.orm import Session


def _db():
    eng = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(eng)
    db = Session(eng)
    u = User(email="a@example.com", password_hash="x", name="A")
    db.add(u); db.flush()
    db.add(Profile(user_id=u.id, data={}))
    p = Posting(user_id=u.id, source="linkedin", url="https://www.linkedin.com/jobs/view/1/", url_key="linkedin:1",
                role_key="acme|frontend", company="Acme", title="Frontend")
    db.add(p); db.flush()
    a = Application(user_id=u.id, posting_id=p.id, status="needs_human")
    db.add(a); db.flush()
    return db, u, a


def test_form_approval_queues_for_next_run():
    db, u, a = _db()
    t = HumanTask(user_id=u.id, kind="review", title="Approve application: Acme — Frontend", payload={}, application_id=a.id)
    db.add(t); db.flush()
    res = _approve(db, u, t, a)
    assert res == {"approve": True}
    assert a.answers["_approved"] is True
    assert a.status == "shortlisted"


def test_email_approval_without_account_is_recorded_not_sent():
    db, u, a = _db()
    rec = OutboundEmail(user_id=u.id, application_id=a.id, to_addr="hr@acme.com", subject="s", body="b", status="awaiting_approval")
    db.add(rec); db.flush()
    t = HumanTask(user_id=u.id, kind="review", title="Approve e-mail application: Acme — Frontend",
                  payload={"email": {"to": "hr@acme.com", "outbound_id": rec.id}}, application_id=a.id)
    db.add(t); db.flush()
    res = _approve(db, u, t, a)
    assert res["approve"] is True and "no e-mail account" in res["error"]
    assert rec.status == "failed"
    assert a.status == "needs_human"  # nothing went out, so nothing is marked applied


def test_declining_an_email_task_keeps_the_application():
    from app.api.runs import resolve, Resolve
    db, u, a = _db()
    a.status = "applied"
    rec = OutboundEmail(user_id=u.id, application_id=a.id, to_addr="hr@acme.com", subject="s", body="b", status="awaiting_approval", kind="follow_up")
    db.add(rec); db.flush()
    t = HumanTask(user_id=u.id, kind="review", title="Approve follow-up #1: Acme — Frontend",
                  payload={"email": {"to": "hr@acme.com", "outbound_id": rec.id, "kind": "follow_up"}}, application_id=a.id)
    db.add(t); db.flush()
    resolve(t.id, Resolve(approve=False), user=u, db=db)
    assert rec.status == "skipped"
    assert a.status == "applied"
    assert t.resolved is True


def test_manual_status_may_move_backwards_but_automation_may_not():
    from app.api.runs import StatusIn, set_status
    db, u, a = _db()
    set_status(a.id, StatusIn(status="interviewing"), user=u, db=db)
    assert a.status == "interviewing"
    # the inbox/agent path: a mis-classified mail cannot rewind an interview
    assert a.move("applied", "inbox: acknowledgement") is False
    assert a.status == "interviewing"
    # a human fixing a slip on the board: allowed, and recorded
    set_status(a.id, StatusIn(status="applied", note="moved on the board"), user=u, db=db)
    assert a.status == "applied"
    assert a.history[-1]["note"].startswith("manual")
