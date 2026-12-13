from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Awaitable, Callable, Literal

from playwright.async_api import Page

from app.core.preflight import GateContext
from app.core.profile_schema import Profile


@dataclass
class PostingData:
    source: str
    url: str
    title: str = ""
    company: str = ""
    location: str = ""
    salary: str = ""
    experience: str = ""
    posted: str = ""
    external_id: str = ""
    easy_apply: bool = False
    apply_url: str = ""
    description: str = ""
    skills: list[str] = field(default_factory=list)
    raw: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {"source": self.source, "url": self.url, "title": self.title,
                "company": self.company, "location": self.location, "salary": self.salary,
                "experience": self.experience, "posted": self.posted, "skills": self.skills,
                "description": self.description, "easy_apply": self.easy_apply,
                "apply_url": self.apply_url, "external_id": self.external_id}


Outcome = Literal["applied", "skipped", "needs_human", "incomplete", "expired", "failed",
                  "external", "dry_run"]


@dataclass
class ApplyResult:
    outcome: Outcome
    reason: str = ""
    evidence: list[str] = field(default_factory=list)
    answers: dict = field(default_factory=dict)
    blocks: list[str] = field(default_factory=list)
    warns: list[str] = field(default_factory=list)
    pending_question: dict | None = None  # {question, options} when needs_human
    external_url: str = ""                 # when the portal hands off to an ATS
    confirmation: str = ""                 # the sentence on the page that proved the submit


AnswerFn = Callable[[str, list[str] | None], Awaitable[str]]


@dataclass
class ApplyContext:
    profile: Profile
    resume_path: str
    gate: GateContext
    answer: AnswerFn                      # (question, options) -> answer | NEEDS_HUMAN
    why_role: Callable[[], Awaitable[str | None]]
    evidence_dir: Path
    tag: str                              # e.g. "app-42"
    log: Callable[[str], None]
    facts: list[tuple[str, str]] = field(default_factory=list)  # confirmed ProfileFacts (pattern, answer)


class PortalAdapter:
    name: str = "base"
    login_url: str = ""
    home_url: str = ""
    supports_search = True
    supports_apply = True

    async def is_logged_in(self, page: Page) -> bool:
        raise NotImplementedError

    async def search(self, page: Page, profile: Profile, limit_per_role: int = 25) -> list[PostingData]:
        raise NotImplementedError

    async def fetch_description(self, page: Page, posting: PostingData) -> str:
        return posting.description

    async def fetch_header(self, page: Page) -> dict:
        """Optional: {title, company} read from the open job page (after fetch_description)."""
        return {}

    async def apply(self, page: Page, posting: PostingData, ctx: ApplyContext) -> ApplyResult:
        raise NotImplementedError

    async def applied_status(self, page: Page) -> list[dict]:
        """Optional: rows from the portal's 'applied jobs' page: {url, company, title, status}."""
        return []
