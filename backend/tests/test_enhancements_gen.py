from datetime import datetime, timedelta, timezone

from app.core.brief import fallback
from app.core.profile_schema import Profile
from app.core.tailor import check, grounding, render_html
from app.inbox.calendar import parse_iso
from app.pipeline.digest import digest_due

RESUME = ("Aditya Pathak. Frontend engineer. Orosoft (2022-2025): Rebuilt a legacy Java trading platform in React and "
          "TypeScript for 100K users; built a Material UI component system; cut API calls 50% with RTK Query caching. "
          "Skills: React, TypeScript, Redux Toolkit, RTK Query, Next.js, Vite, Node. Education: B.E. Computer Engineering, Mumbai University 2021.")


def test_tailor_check_drops_unsupported_claims_and_keeps_grounded_ones():
    structured = {"headline": "Frontend Engineer", "summary": "Frontend engineer who rebuilt a trading platform in React and TypeScript.",
                  "experience": [{"company": "Orosoft", "title": "Frontend Engineer", "period": "2022-2025",
                                  "bullets": ["Rebuilt a legacy Java trading platform in React and TypeScript for 100K users",
                                              "Led a team of 12 engineers across three continents delivering Kubernetes migrations"]},
                                 {"company": "Google", "title": "Staff Engineer", "period": "2019", "bullets": ["Built Search"]}],
                  "skills": ["React", "TypeScript", "Kubernetes"], "education": ["B.E. Computer Engineering, Mumbai University 2021"], "changes": ["moved React work first"]}
    clean, dropped = check(structured, RESUME)
    assert [r["company"] for r in clean["experience"]] == ["Orosoft"]
    assert clean["experience"][0]["bullets"] == ["Rebuilt a legacy Java trading platform in React and TypeScript for 100K users"]
    assert "Kubernetes" not in clean["skills"] and "React" in clean["skills"]
    assert any("Kubernetes" in d for d in dropped) and any("Google" in d for d in dropped)
    assert grounding("React TypeScript trading platform", RESUME) == 1.0
    html = render_html(Profile.model_validate({"identity": {"full_name": "Aditya Pathak", "email": "a@b.c"}}), clean)
    assert "Aditya Pathak" in html and "Orosoft" in html and "Kubernetes" not in html


def test_brief_fallback_uses_profile_and_posting_only():
    prof = Profile.model_validate({"skills": {"core": ["React", "TypeScript"]}, "pitch": {"highlights": ["Rebuilt a trading UI"], "why_looking": "ownership"}})
    b = fallback(prof, "Frontend Engineer", "We need React and TypeScript; Kubernetes experience is a plus.")
    assert any("React" in q["q"] for q in b["likely_questions"]) and b["your_matches"] == ["Rebuilt a trading UI"]
    assert "kubernetes" in b["gaps"] and b["drafted_by"] == "template"


def test_calendar_iso_parsing_defaults_to_ist():
    d = parse_iso("2026-12-20T10:30:00")
    assert d and d.utcoffset() == timedelta(hours=5, minutes=30)
    assert parse_iso("2026-12-20T05:00:00Z").utcoffset() == timedelta(0)
    assert parse_iso("nope") is None


def test_digest_due_only_on_the_chosen_weekday_once():
    prof = Profile.model_validate({"submission": {"digest_weekday": 6}})
    sunday = datetime(2026, 12, 13, 18, 0, tzinfo=timezone.utc)  # a Sunday
    assert digest_due(prof, sunday, None)
    assert not digest_due(prof, sunday, sunday - timedelta(days=1))
    assert digest_due(prof, sunday, sunday - timedelta(days=7))
    assert not digest_due(prof, sunday + timedelta(days=1), None)
