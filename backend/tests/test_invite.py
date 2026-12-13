from app.api.auth import invite_ok
from app.config import settings


def test_no_code_configured_allows_everyone(monkeypatch):
    monkeypatch.setattr(settings, "invite_code", "")
    assert invite_ok("", first_user=False)


def test_first_user_bypasses_gate(monkeypatch):
    monkeypatch.setattr(settings, "invite_code", "friends-only")
    assert invite_ok("", first_user=True)


def test_gate_enforced_after_first_user(monkeypatch):
    monkeypatch.setattr(settings, "invite_code", "friends-only")
    assert not invite_ok("", first_user=False)
    assert not invite_ok("wrong", first_user=False)
    assert invite_ok(" friends-only ", first_user=False)
