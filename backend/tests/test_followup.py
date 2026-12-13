from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from app.core.profile_schema import Profile
from app.inbox import outbound
from app.pipeline.followup import due, match_sent_mail, parse_addresses

NOW = datetime(2026, 12, 13, 9, 0, tzinfo=timezone.utc)


def test_due_respects_wait_and_cap():
    assert not due(NOW - timedelta(days=1), 2, NOW, 0, 1)
    assert due(NOW - timedelta(days=2), 2, NOW, 0, 1)
    assert not due(NOW - timedelta(days=9), 2, NOW, 1, 1)      # cap reached
    assert due(NOW - timedelta(days=9), 2, NOW, 1, 2)
    assert not due(None, 2, NOW, 0, 1)
    assert due(NOW - timedelta(days=5), 0, NOW, 0, 1)            # 0 days still means at least one day


def _app(i, company, title):
    return SimpleNamespace(id=i, posting=SimpleNamespace(company=company, title=title))


def test_match_by_address_then_by_subject():
    acme, beta = _app(1, "Acme Corp", "Senior Frontend Engineer"), _app(2, "Beta Labs", "React Developer")
    index = {"hr@acme.com": [acme]}
    assert match_sent_mail({"to": "HR <HR@acme.com>", "subject": "hi"}, index, [acme, beta]) is acme
    assert match_sent_mail({"to": "someone@else.com", "subject": "Application: React Developer at Beta Labs"}, index, [acme, beta]) is beta
    assert match_sent_mail({"to": "someone@else.com", "subject": "Lunch on Friday?"}, index, [acme, beta]) is None
    assert parse_addresses("A <a@x.com>, b@y.com") == ["a@x.com", "b@y.com"]


def test_follow_up_template_threads_on_original_subject():
    prof = Profile.model_validate({"identity": {"full_name": "Asha Rao", "email": "asha@example.com", "phone": "9000000000"}})
    s, b = outbound.follow_up_template(prof, "Acme", "Frontend Engineer", "Frontend Engineer — Asha Rao", 2)
    assert s == "Re: Frontend Engineer — Asha Rao"
    assert "a couple of days ago" in b and "Asha Rao" in b and "passionate" not in b.lower()
    s2, _ = outbound.follow_up_template(prof, "Acme", "Frontend Engineer", "", 5)
    assert s2 == "Following up: Frontend Engineer — Asha Rao"
    _, b3 = outbound.follow_up_template(prof, "Acme", "Frontend Engineer", "Re: JD", 9, "03 Dec", "Thanks for the JD, what are the next steps?")
    assert "I wrote to you on 03 Dec" in b3 and "applied" not in b3


def test_follow_up_message_has_reply_headers_and_no_attachment(tmp_path):
    tok = SimpleNamespace(encrypted="", account_email="me@gmail.com")
    sender = outbound.GmailSender(tok=tok, from_addr="me@gmail.com", from_name="Asha")
    msg = outbound.build_message(sender, "hr@acme.com", "Re: Frontend", "ping", None, in_reply_to="<abc@mail>")
    assert msg["In-Reply-To"] == "<abc@mail>" and msg["References"] == "<abc@mail>"
    assert list(msg.iter_attachments()) == []


def test_parse_subject_recruiter_threads():
    from app.pipeline.followup import parse_subject
    assert parse_subject("As Discussed :: Job Opportunity at Stewart Title (Frontend Developer)") == ("Stewart Title", "Frontend Developer")
    assert parse_subject("Re: Application for Senior React Developer at Acme Corp") == ("Acme Corp", "Senior React Developer")
    assert parse_subject("Frontend Engineer - Beta Labs") == ("Beta Labs", "Frontend Engineer")
    assert parse_subject("Lunch on Friday?") == ("", "")
    assert parse_subject("Invoice #4411 - Acme Corp") == ("", "")
