import pytest

from app.core import answers
from app.core.profile_schema import Profile


def prof():
    p = Profile()
    p.identity.full_name = "Asha Rao"
    p.identity.email = "asha@example.com"
    p.identity.phone = "9000000000"
    p.employment.notice_period_days = 90
    p.employment.total_experience_years = 4
    p.compensation.current = 13.25
    p.compensation.expected = 20
    p.skills.core = ["React", "TypeScript"]
    p.screening_answers = {"years_react": "4", "requires_visa_sponsorship": "No",
                           "have_own_laptop": "Yes"}
    return p


def test_direct_lookup_units_and_identity():
    p = prof()
    assert answers.direct_lookup("What is your notice period (in days)?", p) == "90"
    assert answers.direct_lookup("Notice period in months", p) == "3"
    assert answers.direct_lookup("Current CTC in LPA?", p) == "13.25"
    assert answers.direct_lookup("Expected salary?", p) == "20"
    assert answers.direct_lookup("Total years of experience", p) == "4"
    assert answers.direct_lookup("How many years of experience do you have with React?", p) == "4"
    p.employment.total_experience_years = 5
    assert answers.direct_lookup("How many years of experience do you have in React.Js?", p) == "4"
    assert answers.direct_lookup("How many years of experience do you have in TypeScript?", p) is None  # no per-skill fact
    assert answers.direct_lookup("Total years of experience", p) == "5"
    assert answers.direct_lookup("How many years of experience do you have in Frontend Development?", p) is None
    assert answers.direct_lookup("First name", p) == "Asha"
    assert answers.direct_lookup("Do you have your own laptop?", p) == "Yes"
    assert answers.direct_lookup("Will you require visa sponsorship?", p) == "No"
    assert answers.direct_lookup("Favourite colour?", p) is None


def test_fact_matching_and_pattern():
    facts = [(answers.pattern_of("Are you comfortable with night shifts?"), "No")]
    assert answers.match_fact("Comfortable with night shifts?", facts) == "No"
    assert answers.match_fact("Do you have a passport?", facts) is None


def test_pick_option():
    assert answers._pick_option("90", ["0-30 days", "31-60 days", "61-90 days", "90+ days"]) == "61-90 days"
    assert answers._pick_option("Yes", ["Yes", "No"]) == "Yes"
    assert answers._pick_option("4", ["1", "2", "3", "4", "5+"]) == "4"
    assert answers._pick_option("Purple", ["Red", "Blue"]) is None


@pytest.mark.asyncio
async def test_answer_question_without_llm_returns_needs_human(monkeypatch):
    async def boom(*a, **k):
        raise answers.router.LLMUnavailable("down")
    monkeypatch.setattr(answers.router, "complete", boom)
    assert await answers.answer_question("Favourite colour?", prof(), []) == answers.NEEDS_HUMAN
    assert await answers.answer_question("Notice period?", prof(), [], ["0-30 days", "90+ days"]) == "90+ days"


def test_direct_lookup_covers_the_name_fields_a_career_page_asks():
    from app.core.answers import direct_lookup
    from app.core.profile_schema import Profile
    prof = Profile.model_validate({"identity": {"full_name": "Aditya R Pathak", "email": "a@b.c", "phone": "9000000000"}})
    assert direct_lookup("First Name", prof) == "Aditya"
    assert direct_lookup("Last Name *", prof) == "Pathak"
    assert direct_lookup("Email Address", prof) == "a@b.c"
    assert direct_lookup("Phone", prof) == "9000000000"
