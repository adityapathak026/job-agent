from app.core import portal_health
from app.core.insights import compute
from app.core.routing import choose_resume
from app.core.similarity import description_similarity, find_duplicate, is_agency

JD = ("We are looking for a Frontend Developer with strong React and TypeScript skills to build real-time "
      "trading interfaces. You will own the component library, optimise rendering performance, work with "
      "WebSocket feeds, Redux Toolkit and RTK Query, and collaborate with backend engineers on API contracts. "
      "Requirements: 3+ years React, TypeScript, testing with Jest, CI/CD familiarity, strong communication. "
      "Nice to have: Next.js, Material UI, performance profiling, accessibility. Hybrid in Mumbai.")


def test_same_job_via_agency_is_detected_as_duplicate():
    agency = {"id": 2, "title": "React Developer", "company": "Acme Staffing Solutions", "description": "Hiring for our client. " + JD, "status": "discovered"}
    direct = {"id": 1, "title": "Frontend Developer (React)", "company": "Orbit Trading", "description": JD, "status": "applied"}
    unrelated = {"id": 3, "title": "Frontend Developer", "company": "Other", "description": "Angular shop building CMS dashboards for a media group " * 8, "status": "applied"}
    d = find_duplicate(agency, [unrelated, direct])
    assert d and d["id"] == 1 and d["similarity"] >= 0.55
    assert is_agency("Acme Staffing Solutions") and is_agency("Nice Co", "we are hiring for our client")
    assert not is_agency("Orbit Trading", JD)
    assert description_similarity(JD, "short") == 0.0


def test_insights_suggest_a_higher_threshold_when_low_bands_never_convert():
    apps = []
    for i in range(8):
        apps.append({"id": i, "score": 62, "status": "applied", "history": [{"status": "applied"}], "source": "naukri", "title": "React Developer"})
    for i in range(8):
        apps.append({"id": 100 + i, "score": 82, "status": "screening" if i < 4 else "applied", "history": [{"status": "applied"}], "source": "linkedin", "title": "Senior Frontend Engineer"})
    r = compute(apps, current_threshold=60)
    assert r["enough_data"] and r["sent"] == 16 and r["positive"] == 4
    assert r["suggestion"] and r["suggestion"]["threshold"] == 80
    assert r["sources"][0]["source"] in ("naukri", "linkedin")
    assert any(w["word"] == "frontend" and w["rate"] == 0.5 for w in r["title_words"])


def test_insights_stay_quiet_without_data():
    r = compute([{"id": 1, "score": 70, "status": "applied", "history": [], "source": "x", "title": "y"}], 60)
    assert not r["enough_data"] and r["suggestion"] is None


def test_resume_routing_prefers_matching_focus_and_falls_back_to_primary():
    rs = [{"id": 1, "is_primary": True, "focus": "react, typescript, frontend", "text": ""},
          {"id": 2, "is_primary": False, "focus": "node, express, backend, api", "text": ""}]
    assert choose_resume(rs, "Backend Engineer (Node.js)", "Build Express APIs and services")["id"] == 2
    assert choose_resume(rs, "Frontend Engineer", "React and TypeScript UI")["id"] == 1
    assert choose_resume(rs, "Data Analyst", "SQL dashboards")["reason"] == "primary résumé"
    assert choose_resume([rs[0]], "anything", "")["id"] == 1


def test_portal_health_pauses_on_signals():
    h, why = portal_health.record({}, "captcha")
    assert why is None
    h, why = portal_health.record(h, "captcha")
    assert why and "captcha" in why and h.get("pause_reason")
    h2, why2 = portal_health.record({}, "page", "We've restricted your account due to unusual activity")
    assert why2 and "unusual activity" in why2.lower() or "restricted" in why2.lower()
    h3 = portal_health.resume(h2)
    assert "pause_reason" not in h3 and h3["consecutive_failures"] == 0
    h4 = {}
    for _ in range(3):
        h4, why4 = portal_health.record(h4, "failure")
    assert why4 and "3 failures" in why4
    h4, _ = portal_health.record(h4, "ok")
    assert h4["consecutive_failures"] == 0
