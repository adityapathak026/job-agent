"""Interview preparation for an application that reached a conversation. Model first,
grounded in the posting and the thread; a deterministic skeleton when no tier answers."""

from __future__ import annotations

import logging
import re

from app.core.profile_schema import Profile
from app.llm import prompts, router

log = logging.getLogger(__name__)


def fallback(prof: Profile, title: str, description: str) -> dict:
    jd = (description or "").lower()
    matches = [s for s in prof.skills.core + prof.skills.secondary if s.lower() in jd]
    missing = [w for w in re.findall(r"\b(kubernetes|docker|aws|gcp|azure|graphql|angular|vue|python|java|go|rust|"
                                      r"node|next\.?js|react native|flutter|sql|nosql|mongodb|postgres|redis|kafka)\b", jd)
               if w not in jd.replace(" ", "") or w.lower() not in " ".join(prof.skills.core + prof.skills.secondary).lower()]
    return {
        "company_notes": [],
        "likely_questions": [{"q": f"Tell me about your experience with {s}.", "angle": f"{s} is in your core skills"} for s in matches[:4]]
                            + [{"q": f"Why {title}, why now?", "angle": prof.pitch.why_looking or "your stated reason for looking"}],
        "your_matches": [h for h in prof.pitch.highlights[:4]],
        "gaps": sorted(set(missing))[:5],
        "questions_to_ask": ["What does success look like in the first 90 days?", "How is the team structured and who would I work with day to day?",
                             "What are the biggest technical challenges this quarter?", "How do you review and ship frontend work?"],
        "logistics": [], "drafted_by": "template",
    }


async def build(prof: Profile, facts: list[tuple[str, str]], company: str, title: str, description: str, thread: str = "") -> dict:
    from app.core.answers import _grounding
    try:
        res = await router.complete(prompts.load("interview_brief").format(company=company, title=title,
                                    description=(description or "")[:5000], thread=(thread or "")[:2500]),
                                    system=_grounding(prof, facts), want_json=True, max_tokens=1200, temperature=0.3)
        d = res.data if isinstance(res.data, dict) else None
        if d and (d.get("likely_questions") or d.get("your_matches")):
            d["drafted_by"] = f"{res.provider}/{res.model}"
            return d
    except router.LLMUnavailable as e:
        log.warning("brief degraded: %s", e)
    return fallback(prof, title, description)
