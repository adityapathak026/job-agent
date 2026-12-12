from app.core.filters import deterministic_reject, experience_bounds
from app.core.profile_schema import Profile


def prof():
    p = Profile()
    p.exclusions.titles = ["Intern", "QA", "Sales"]
    p.exclusions.keywords = ["registration fee"]
    p.exclusions.companies = ["BodyShop Staffing"]
    p.exclusions.max_experience_required_years = 8
    p.exclusions.min_salary = 14
    p.employment.notice_period_days = 90
    p.preferences.min_experience_filter_years = 2
    return p


def test_title_word_match_not_substring():
    assert deterministic_reject({"title": "QA Engineer"}, prof()) == "excluded-title:QA"
    assert deterministic_reject({"title": "Quality Frontend Engineer"}, prof()) is None
    assert deterministic_reject({"title": "Internal Tools Engineer"}, prof()) is None
    assert deterministic_reject({"title": "Frontend Intern"}, prof()) == "excluded-title:Intern"


def test_experience_lower_bound_governs():
    assert experience_bounds("8 to 13 Yrs") == (8, 13)
    assert experience_bounds("10+ years") == (10, None)
    assert deterministic_reject({"title": "FE", "experience": "10-15 Yrs"}, prof()).startswith("experience-too-senior")
    assert deterministic_reject({"title": "FE", "experience": "3-7 Yrs"}, prof()) is None
    assert deterministic_reject({"title": "FE", "experience": "0-1 Yrs"}, prof()).startswith("experience-too-junior")


def test_salary_floor_only_when_unit_is_clear():
    assert deterministic_reject({"title": "FE", "salary": "6-9 LPA"}, prof()) == "salary-below-floor:6-9 LPA"
    assert deterministic_reject({"title": "FE", "salary": "Not disclosed"}, prof()) is None
    assert deterministic_reject({"title": "FE", "salary": "12-18 Lacs PA"}, prof()) is None


def test_keyword_company_and_immediate_joiner():
    assert deterministic_reject({"title": "FE", "description": "Pay a registration fee"}, prof()) == \
        "excluded-keyword:registration fee"
    assert deterministic_reject({"title": "FE", "company": "BodyShop Staffing LLP"}, prof()) == \
        "excluded-company:BodyShop Staffing"
    assert deterministic_reject({"title": "FE", "description": "Immediate joiners only"}, prof()) == \
        "immediate-joiner-only"
