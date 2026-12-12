import pytest

from app.core import scoring
from app.core.profile_schema import Profile


@pytest.mark.asyncio
async def test_scoring_never_fabricates_when_llm_down(monkeypatch):
    async def boom(*a, **k):
        raise scoring.router.LLMUnavailable("down")
    monkeypatch.setattr(scoring.router, "complete", boom)
    prof = Profile()
    prof.exclusions.titles = ["Intern"]
    rows = await scoring.score_postings([{"id": 1, "title": "Frontend Intern"}, {"id": 2, "title": "Frontend Engineer"}], prof, 60)
    by = {r["id"]: r for r in rows}
    assert by[1]["verdict"] == "rejected" and by[1]["score"] == 0
    assert by[2]["verdict"] == "needs_scoring" and by[2]["score"] is None


@pytest.mark.asyncio
async def test_scoring_parses_model_output(monkeypatch):
    async def fake(*a, **k):
        return scoring.router.LLMResult(text="", provider="test", model="m", data={"scores": [
            {"i": 0, "score": 82, "core_stack": 28, "reject": False, "why": "strong"},
            {"i": 1, "score": 40, "reject": False, "why": "backend-primary"},
            {"i": 2, "score": 90, "reject": True, "why": "IIT only"}]})
    monkeypatch.setattr(scoring.router, "complete", fake)
    rows = await scoring.score_postings([{"id": 1, "title": "A"}, {"id": 2, "title": "B"}, {"id": 3, "title": "C"}], Profile(), 60)
    by = {r["id"]: r for r in rows}
    assert by[1]["verdict"] == "shortlist" and by[1]["breakdown"]["core_stack"] == 28
    assert by[2]["verdict"] == "rejected"
    assert by[3]["verdict"] == "rejected"
