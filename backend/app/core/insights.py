"""What is actually working, computed from this user's own outcomes. Pure functions over
application rows so they are testable; the API wraps them."""

from __future__ import annotations

import re
from collections import Counter, defaultdict

POSITIVE = ("screening", "interviewing", "offer")
SENT = ("applied", "incomplete", "screening", "interviewing", "offer", "rejected")
BANDS = (("0-39", 0, 39), ("40-59", 40, 59), ("60-69", 60, 69), ("70-79", 70, 79), ("80-100", 80, 100))
_STOP = {"senior", "junior", "lead", "developer", "engineer", "software", "sde", "ii", "iii", "the", "and", "with"}


def _ever(app: dict, statuses: tuple[str, ...]) -> bool:
    seen = {h.get("status") for h in app.get("history") or []} | {app.get("status")}
    return bool(seen & set(statuses))


def band_of(score: int | None) -> str | None:
    if score is None:
        return None
    for name, lo, hi in BANDS:
        if lo <= score <= hi:
            return name
    return None


def compute(apps: list[dict], current_threshold: int, min_sample: int = 5) -> dict:
    """apps: [{id, score, status, history, source, title}]. Returns bands, sources, title words,
    and a threshold suggestion that only speaks when there is enough data."""
    sent = [a for a in apps if _ever(a, SENT)]
    by_band: dict[str, dict] = {name: {"band": name, "sent": 0, "positive": 0} for name, _, _ in BANDS}
    by_source: dict[str, dict] = defaultdict(lambda: {"sent": 0, "positive": 0})
    words_sent, words_pos = Counter(), Counter()
    for a in sent:
        pos = _ever(a, POSITIVE)
        b = band_of(a.get("score"))
        if b:
            by_band[b]["sent"] += 1
            by_band[b]["positive"] += int(pos)
        src = a.get("source") or "?"
        by_source[src]["sent"] += 1
        by_source[src]["positive"] += int(pos)
        ws = {w for w in re.findall(r"[a-z]+", (a.get("title") or "").lower()) if len(w) > 2 and w not in _STOP}
        words_sent.update(ws)
        if pos:
            words_pos.update(ws)
    for d in list(by_band.values()) + list(by_source.values()):
        d["rate"] = round(d["positive"] / d["sent"], 2) if d["sent"] else None
    total_pos = sum(1 for a in sent if _ever(a, POSITIVE))
    overall = round(total_pos / len(sent), 2) if sent else None
    title_words = [{"word": w, "sent": n, "positive": words_pos[w], "rate": round(words_pos[w] / n, 2)}
                   for w, n in words_sent.most_common(40) if n >= 3]
    title_words.sort(key=lambda x: (-x["rate"], -x["sent"]))

    suggestion = None
    bands_with_data = [d for d in by_band.values() if d["sent"] >= min_sample]
    if len(sent) >= min_sample * 2 and bands_with_data and overall is not None:
        # The lowest band whose response rate is at least the overall rate; raise the threshold to it.
        order = [name for name, _, _ in BANDS]
        for d in sorted(bands_with_data, key=lambda d: order.index(d["band"])):
            lo = int(d["band"].split("-")[0])
            if d["rate"] is not None and d["rate"] >= overall and lo > current_threshold:
                suggestion = {"threshold": lo, "reason": f"postings scored {d['band']} got a reply {int(d['rate'] * 100)}% of the time, "
                                                        f"against {int(overall * 100)}% overall; below that band almost nothing converted"}
                break
        below = [d for d in bands_with_data if int(d["band"].split("-")[0]) < current_threshold]
        if suggestion is None and below and all((d["rate"] or 0) >= overall for d in below):
            suggestion = {"threshold": max(0, current_threshold - 10),
                          "reason": "lower-scored postings converted as well as the rest; the threshold may be leaving roles on the table"}
    return {"sent": len(sent), "positive": total_pos, "overall_rate": overall, "bands": list(by_band.values()),
            "sources": [{"source": k, **v} for k, v in sorted(by_source.items(), key=lambda kv: -kv[1]["sent"])],
            "title_words": title_words[:12], "suggestion": suggestion,
            "enough_data": len(sent) >= min_sample * 2}
