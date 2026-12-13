from app.core.profile_schema import Profile
from app.inbox.outbound import fallback_draft, should_email


def test_policy_off_never_mails():
    assert should_email("off", "failed", ["hr@acme.com"], set())[0] == ""


def test_fallback_only_when_form_path_failed():
    assert should_email("fallback", "applied", ["hr@acme.com"], set())[0] == ""
    assert should_email("fallback", "dry_run", ["hr@acme.com"], set())[0] == ""
    assert should_email("fallback", "needs_human", ["hr@acme.com"], set())[0] == "hr@acme.com"
    assert should_email("fallback", "failed", ["hr@acme.com"], set())[0] == "hr@acme.com"


def test_always_mails_but_never_the_same_address_twice():
    assert should_email("always", "applied", ["HR@acme.com"], set())[0] == "hr@acme.com"
    assert should_email("always", "applied", ["hr@acme.com"], {"hr@acme.com"})[0] == ""
    assert should_email("always", "applied", ["hr@acme.com", "talent@acme.com"], {"hr@acme.com"})[0] == "talent@acme.com"


def test_fallback_draft_uses_only_profile_facts():
    prof = Profile.model_validate({
        "identity": {"full_name": "Asha Rao", "email": "asha@example.com", "phone": "9000000000", "location": "Pune"},
        "employment": {"total_experience_years": 4, "current_company": "Orbit", "notice_period_days": 60},
        "skills": {"core": ["React", "TypeScript"]},
        "pitch": {"headline": "a frontend engineer who ships fast, real-time UIs", "highlights": ["Rebuilt a trading UI used by 100K traders"]},
    })
    subject, body = fallback_draft(prof, "Acme", "Senior Frontend Engineer")
    assert subject == "Senior Frontend Engineer — Asha Rao"
    for must in ("Acme", "4 years", "Orbit", "React, TypeScript", "100K traders", "60 days", "Pune", "attached", "asha@example.com"):
        assert must in body, must
    assert "passionate" not in body.lower()
