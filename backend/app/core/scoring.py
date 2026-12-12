"""Fit scoring. Deterministic rejects first (free, exact), then the model in batches of
six — the free tier limits requests, not tokens. If no tier can answer, rows come back
with score=None / verdict "needs_scoring" rather than a fabricated number."""

from __future__ import annotations

import json
import logging

from app.core.filters import deterministic_reject, posting_text
from app.core.profile_schema import Profile
from app.llm import prompts, router

log = logging.getLogger(__name__)
BATCH = 6
BREAKDOWN_KEYS = ("core_stack", "seniority", "compensation", "role_primary", "notice_compat",
                  "company_quality")


def _system(prof: Profile) -> str:
    p = prof.preferences
    years = prof.employment.total_experience_years
    return prompts.load("score").format(
        profile=json.dumps({
            "experience_years": years,
            "current_title": prof.employment.current_title,
            "skills": prof.skills.model_dump(),
            "target_roles": p.target_roles,
            "expected_compensation": f"{prof.compensation.expected} {prof.compensation.unit}",
            "notice_period_days": prof.employment.notice_period_days,
            "headline": prof.pitch.headline,
            "locations": p.locations, "work_mode": p.work_mode,
        }, indent=1),
        core_skills=", ".join(prof.skills.core) or "unspecified",
        exp_lo=max(0, int(years) - 1), exp_hi=int(years) + 3,
        expected=prof.compensation.expected, unit=prof.compensation.unit,
        target_roles=", ".join(p.target_roles) or "unspecified",
        notice_days=prof.employment.notice_period_days,
    )


async def score_batch(batch: list[dict], prof: Profile) -> tuple[dict[int, dict], str]:
    listing = "\n\n".join(f"--- POSTING {i} ---\n{posting_text(j)}" for i, j in enumerate(batch))
    res = await router.complete(listing, system=_system(prof), want_json=True,
                                max_tokens=300 + 160 * len(batch), temperature=0.1)
    rows = res.data.get("scores") if isinstance(res.data, dict) else res.data
    if not isinstance(rows, list):
        raise router.LLMUnavailable(f"{res.model}: no scores array")
    return {r["i"]: r for r in rows if isinstance(r, dict) and isinstance(r.get("i"), int)}, \
        f"{res.provider}/{res.model}"


async def score_postings(postings: list[dict], prof: Profile, threshold: int) -> list[dict]:
    """Annotate each posting dict with score / verdict / why / breakdown / scored_by.
    verdict: rejected | shortlist | needs_scoring"""
    out, to_score = [], []
    for j in postings:
        reason = deterministic_reject(j, prof)
        if reason:
            out.append({**j, "score": 0, "verdict": "rejected", "why": reason})
        else:
            to_score.append(j)

    degraded = None
    for start in range(0, len(to_score), BATCH):
        batch = to_score[start:start + BATCH]
        if degraded is None:
            try:
                by_i, model = await score_batch(batch, prof)
            except router.LLMUnavailable as e:
                degraded = str(e)
                log.warning("scoring degraded: %s", e)
        if degraded is not None:
            out.extend({**j, "score": None, "verdict": "needs_scoring", "why": degraded[:160]}
                       for j in batch)
            continue
        for i, j in enumerate(batch):
            r = by_i.get(i)
            if not r:
                out.append({**j, "score": None, "verdict": "needs_scoring",
                            "why": "model skipped this posting"})
                continue
            s = r.get("score")
            s = max(0, min(100, int(s))) if isinstance(s, (int, float)) else None
            verdict = ("rejected" if r.get("reject") or (s is not None and s < threshold)
                       else "shortlist" if s is not None else "needs_scoring")
            out.append({**j, "score": s, "verdict": verdict, "why": (r.get("why") or "")[:160],
                        "breakdown": {k: r.get(k) for k in BREAKDOWN_KEYS if k in r},
                        "scored_by": model})
    out.sort(key=lambda r: (r.get("score") is None, -(r.get("score") or 0)))
    return out
