from app.portals.generic_portal import canonical, pick_job_links

RESULTS = "https://jobs.example.com/search?q=react&page=1"


def test_keeps_job_links_drops_nav_and_dedupes():
    anchors = [
        {"href": "/jobs/12345-senior-react-developer?utm_source=x", "text": "Senior React Developer",
         "context": "Senior React Developer\nAcme Corp\nPune · 3-6 yrs\n2 days ago", "hint": False},
        {"href": "https://jobs.example.com/jobs/12345-senior-react-developer", "text": "Senior React Developer", "context": "", "hint": True},
        {"href": "/login", "text": "Sign in", "context": "", "hint": False},
        {"href": "/search?q=react&page=2", "text": "Next", "context": "", "hint": False},
        {"href": "/about", "text": "About the company and our mission", "context": "", "hint": False},
        {"href": "/openings/frontend-lead", "text": "Frontend Lead", "context": "Frontend Lead\nBeta Labs\nRemote", "hint": False},
        {"href": "https://jobs.example.com/search?q=react&page=1", "text": "Search results again", "context": "", "hint": True},
    ]
    picks = pick_job_links(anchors, RESULTS)
    assert [p["title"] for p in picks] == ["Senior React Developer", "Frontend Lead"]
    assert picks[0]["company"] == "Acme Corp"
    assert picks[1]["company"] == "Beta Labs"
    assert picks[0]["url"].startswith("https://jobs.example.com/jobs/12345")


def test_canonical_strips_tracking_and_fragment():
    a = canonical("https://X.com/jobs/1/?utm_source=a&refId=b&id=9#top")
    assert a == "https://x.com/jobs/1?id=9"
