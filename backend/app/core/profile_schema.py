"""The candidate profile: the ONLY source of facts the agent may assert about a user.

Every screening answer, every scoring input and every pitch sentence is grounded here.
If a form asks for something not in this profile, the agent creates a HumanTask and
moves on — it never invents a value."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class Identity(BaseModel):
    full_name: str = ""
    email: str = ""
    phone: str = ""
    gender: str | None = None
    location: str = ""
    country: str = "India"
    linkedin: str | None = None
    portfolio: str | None = None
    github: str | None = None


class Employment(BaseModel):
    current_company: str | None = None
    current_title: str | None = None
    currently_employed: bool = True
    serving_notice: bool = False
    notice_period_days: int = 30
    total_experience_years: float = 0
    experience_note: str | None = None


class Compensation(BaseModel):
    current: float | None = None
    current_fixed: float | None = None
    current_variable: float | None = None
    expected: float | None = None
    currency: str = "INR"
    unit: Literal["LPA", "annual", "monthly"] = "LPA"
    negotiable: bool = True


class Education(BaseModel):
    degree: str = ""
    field: str = ""
    university: str = ""
    highest_qualification: str = ""
    graduation_year: int | None = None


class Preferences(BaseModel):
    target_roles: list[str] = Field(default_factory=list)
    locations: list[str] = Field(default_factory=lambda: ["Any"])
    search_location: str = "India"  # what we type into portal location boxes
    open_to_relocation: bool = True
    work_mode: list[str] = Field(default_factory=lambda: ["Remote", "Hybrid", "On-site"])
    min_experience_filter_years: int = 0
    max_experience_filter_years: int = 15
    posted_within_days: int = 7


class Skills(BaseModel):
    core: list[str] = Field(default_factory=list)
    secondary: list[str] = Field(default_factory=list)
    domain: list[str] = Field(default_factory=list)


class Pitch(BaseModel):
    headline: str = ""
    highlights: list[str] = Field(default_factory=list)
    why_looking: str = ""


class Exclusions(BaseModel):
    titles: list[str] = Field(default_factory=lambda: ["Intern", "Trainee", "Fresher"])
    keywords: list[str] = Field(default_factory=lambda: [
        "unpaid", "commission only", "registration fee", "training fee"])
    companies: list[str] = Field(default_factory=list)
    max_experience_required_years: int | None = None
    min_salary: float | None = None  # same unit as compensation


class Submission(BaseModel):
    mode: Literal["full_auto", "approve_each", "dry_run"] = "full_auto"
    daily_cap: int = 8
    score_threshold: int = 60
    portals: list[str] = Field(default_factory=lambda: [
        "linkedin", "naukri", "shine", "indeed", "wellfound"])
    ats_enabled: bool = True
    # off: never e-mail · fallback: e-mail the recruiter only when no form could be submitted
    # · always: e-mail whenever a posting lists a recruiter address (in addition to the form)
    email_applications: Literal["off", "fallback", "always"] = "fallback"
    # Follow up by e-mail when a recruiter has not replied. Needs Gmail connected (to see replies).
    follow_up_enabled: bool = True
    follow_up_days: int = 2        # wait this long after the last touch (ours or the user's own mail)
    max_follow_ups: int = 1        # per application
    resume_routing: bool = True    # pick the uploaded résumé whose focus best matches the posting
    tailor_resume: bool = True     # re-emphasise (never invent) the chosen résumé for each posting
    stop_loss: bool = True         # pause a portal on captcha bursts / access-denied / unusual-activity pages
    notify_email: bool = True      # e-mail yourself when an interview invite lands or tasks need you
    digest_enabled: bool = True    # weekly summary e-mail
    digest_weekday: int = 6        # 0=Mon … 6=Sun
    # Housekeeping. Records are kept forever (dedupe and insights need them); only files go.
    artifact_retention_days: int = 90   # delete screenshots/tailored PDFs/run logs of closed applications after this; 0 = never
    reconsider_skipped_days: int = 0    # re-score postings skipped on score after this many days; 0 = never
    telegram_tasks: bool = True         # push approvals/questions/logins to the linked Telegram chat
    telegram_run_summary: bool = False  # also a one-line summary after every run


class Profile(BaseModel):
    identity: Identity = Field(default_factory=Identity)
    employment: Employment = Field(default_factory=Employment)
    compensation: Compensation = Field(default_factory=Compensation)
    education: Education = Field(default_factory=Education)
    preferences: Preferences = Field(default_factory=Preferences)
    skills: Skills = Field(default_factory=Skills)
    pitch: Pitch = Field(default_factory=Pitch)
    # Verbatim answers for recurring yes/no and short-text questions.
    screening_answers: dict[str, str] = Field(default_factory=dict)
    exclusions: Exclusions = Field(default_factory=Exclusions)
    submission: Submission = Field(default_factory=Submission)
    watched_companies: list[str] = Field(default_factory=list)  # ATS boards to poll
    accepted_automation_risk: bool = False

    def facts_blob(self) -> dict:
        """The profile minus operational sections — what the model may quote."""
        d = self.model_dump()
        for k in ("submission", "exclusions", "watched_companies", "accepted_automation_risk"):
            d.pop(k, None)
        return d

    def ready_for_autonomy(self) -> list[str]:
        """Return the reasons this profile cannot run unattended (empty = ready)."""
        missing = []
        if not self.identity.full_name or not self.identity.email:
            missing.append("identity.full_name/email")
        if not self.preferences.target_roles:
            missing.append("preferences.target_roles")
        if not self.skills.core:
            missing.append("skills.core")
        if self.compensation.expected is None:
            missing.append("compensation.expected")
        if not self.accepted_automation_risk:
            missing.append("accepted_automation_risk")
        return missing
