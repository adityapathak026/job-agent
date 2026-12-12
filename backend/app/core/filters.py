"""Deterministic rejects — exact, free, and more reliable than a model for these.
Ported from score.py's deterministic_reject, driven entirely by the user's profile."""

from __future__ import annotations

import re

from app.core.profile_schema import Profile


def posting_text(j: dict) -> str:
    parts = []
    for k in ("title", "company", "location", "experience", "salary", "skills", "posted",
              "description", "snippet"):
        v = j.get(k)
        if not v:
            continue
        if isinstance(v, list):
            v = ", ".join(str(x) for x in v)
        parts.append(f"{k}: {v}")
    return "\n".join(parts)[:4000]


def _title_has(title: str, bad: str) -> bool:
    # Word-ish match: "QA" must not fire on "Quality", "Intern" not on "Internal Tools".
    b = bad.lower()
    return b in title.split() or f" {b} " in f" {title} " or title.startswith(b + " ")


def experience_bounds(exp: str | None) -> tuple[int | None, int | None]:
    """'8 to 13 Yrs' -> (8, 13); '10+ years' -> (10, None); '' -> (None, None)."""
    nums = [int(n) for n in re.findall(r"\d+", str(exp or ""))[:2]]
    if not nums:
        return None, None
    if len(nums) == 1:
        return nums[0], None
    return min(nums), max(nums)


def deterministic_reject(j: dict, prof: Profile) -> str | None:
    """Return a reason if the posting is excluded outright, else None."""
    ex = prof.exclusions
    title = (j.get("title") or "").lower()
    company = (j.get("company") or "").lower()
    blob = f"{title} {posting_text(j).lower()}"

    for bad in ex.titles:
        if bad and _title_has(title, bad):
            return f"excluded-title:{bad}"
    for kw in ex.keywords:
        if kw and kw.lower() in blob:
            return f"excluded-keyword:{kw}"
    for c in ex.companies:
        if c and c.lower() in company:
            return f"excluded-company:{c}"

    lo, _ = experience_bounds(j.get("experience"))
    if ex.max_experience_required_years is not None and lo is not None \
            and lo > ex.max_experience_required_years:
        return f"experience-too-senior:{j.get('experience')}"
    if prof.preferences.min_experience_filter_years and lo is not None:
        _, hi = experience_bounds(j.get("experience"))
        if hi is not None and hi < prof.preferences.min_experience_filter_years:
            return f"experience-too-junior:{j.get('experience')}"

    if ex.min_salary is not None:
        sal = j.get("salary") or ""
        m = re.findall(r"\d+(?:\.\d+)?", sal.replace(",", ""))
        # Only act when the salary is clearly in the profile's unit (LPA/Lacs text).
        if m and re.search(r"lpa|lacs?|lakh", sal, re.I):
            top = max(float(x) for x in m)
            if top < ex.min_salary:
                return f"salary-below-floor:{sal}"

    if re.search(r"immediate joiners? only|only immediate joiners?", blob) \
            and prof.employment.notice_period_days > 15:
        return "immediate-joiner-only"
    return None
