"""Near-duplicate postings across sources, and staffing-agency reposts.

The same job shows up on LinkedIn, Naukri and three agencies under slightly different
titles and company names. The role key catches exact company+title repeats; this catches
the rest by comparing description text, so one job is applied to once."""

from __future__ import annotations

import re

from app.core.identity import norm_text

AGENCY_NAME = re.compile(r"\b(staffing|consultan(cy|ts|ting)|recruit(ers|ment|ing)|manpower|placements?|"
                         r"hr (services|solutions)|talent (partners|solutions|acquisition)|workforce|outsourc)", re.I)
AGENCY_TEXT = re.compile(r"\b(our client|on behalf of (our|a) client|client of ours|for one of our clients|"
                         r"leading client|hiring for (a|our) client)\b", re.I)
_STOP = {"and", "the", "with", "for", "you", "our", "are", "will", "have", "this", "that", "from", "your",
         "all", "can", "job", "role", "work", "team", "skills", "experience", "years", "about", "who", "what"}


def shingles(text: str, k: int = 3) -> set[str]:
    words = [w for w in re.findall(r"[a-z0-9+#.]+", (text or "").lower()) if len(w) > 2 and w not in _STOP]
    return {" ".join(words[i:i + k]) for i in range(max(0, len(words) - k + 1))}


def description_similarity(a: str, b: str, limit: int = 3000) -> float:
    """Jaccard similarity of 3-word shingles over the first `limit` characters. 0..1."""
    sa, sb = shingles((a or "")[:limit]), shingles((b or "")[:limit])
    if len(sa) < 20 or len(sb) < 20:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def is_agency(company: str, description: str = "") -> bool:
    return bool(AGENCY_NAME.search(company or "")) or bool(AGENCY_TEXT.search((description or "")[:4000]))


def title_overlap(a: str, b: str) -> float:
    """Share of the shorter title's meaningful words found in the other title."""
    wa = {w for w in norm_text(a).split() if len(w) > 2}
    wb = {w for w in norm_text(b).split() if len(w) > 2}
    if not wa or not wb:
        return 0.0
    return len(wa & wb) / min(len(wa), len(wb))


def find_duplicate(candidate: dict, others: list[dict], threshold: float = 0.55) -> dict | None:
    """`candidate` and `others` are dicts with title, company, description, status, id.
    Returns the other posting this one duplicates, preferring ones already applied to."""
    best, best_score = None, 0.0
    for o in others:
        if title_overlap(candidate.get("title", ""), o.get("title", "")) < 0.5:
            continue
        sim = description_similarity(candidate.get("description", ""), o.get("description", ""))
        if sim >= threshold and sim > best_score:
            best, best_score = o, sim
    return {**best, "similarity": round(best_score, 2)} if best else None
