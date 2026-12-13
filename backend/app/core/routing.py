"""Which uploaded résumé fits a posting best. Each résumé can carry a `focus` line
(keywords it is strongest for); without one, its own text is the signal."""

from __future__ import annotations

import re

_STOP = {"and", "the", "with", "for", "you", "our", "are", "will", "have", "this", "that", "from", "your"}


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9+#.]{2,}", (text or "").lower()) if w not in _STOP}


def choose_resume(resumes: list[dict], title: str, description: str) -> dict | None:
    """resumes: [{id, is_primary, focus, text}]. Returns the best row plus a `reason`; falls back
    to the primary when nothing distinguishes them (so routing never surprises)."""
    if not resumes:
        return None
    primary = next((r for r in resumes if r.get("is_primary")), resumes[0])
    posting = _words(f"{title} {title} {description[:4000]}")
    scored = []
    for r in resumes:
        focus = _words(r.get("focus") or "")
        if focus:
            hit = focus & posting
            score = len(hit) / len(focus)
            why = f"focus matched: {', '.join(sorted(hit)[:4])}" if hit else "focus did not match"
        else:
            own = _words((r.get("text") or "")[:6000])
            hit = own & _words(title)
            score = 0.3 * (len(hit) / max(1, len(_words(title))))
            why = "no focus set; matched on title words" if hit else "no focus set"
        scored.append((score, r, why))
    scored.sort(key=lambda t: -t[0])
    best_score, best, why = scored[0]
    if len(resumes) == 1 or best_score <= 0 or best_score == (next((s for s, r, _ in scored if r is primary), 0)):
        return {**primary, "reason": "primary résumé"}
    return {**best, "reason": why}
