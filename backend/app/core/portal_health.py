"""Stop-loss for portal accounts. The agent cannot remove the ToS risk, but it can notice the
warning signs and stop before an account is restricted. Counters live on PortalSession.health."""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

WARNING = re.compile(r"unusual activity|verify (it'?s|that it'?s) you|we('ve| have) restricted|account (has been )?"
                     r"(restricted|suspended|locked)|access denied|too many requests|temporarily (blocked|restricted)|"
                     r"security verification|are you a robot|automated (queries|traffic)", re.I)
CAPTCHA_PER_RUN = 2
FAILURES_IN_ROW = 3


def _fresh(h: dict | None) -> dict:
    h = dict(h or {})
    h.setdefault("captchas", [])          # ISO timestamps, last 24 h
    h.setdefault("consecutive_failures", 0)
    h.setdefault("last_signal", "")
    return h


def _prune(stamps: list[str], hours: int = 24) -> list[str]:
    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
    out = []
    for s in stamps:
        try:
            if datetime.fromisoformat(s) >= cutoff:
                out.append(s)
        except ValueError:
            continue
    return out


def record(health: dict | None, event: str, page_text: str = "") -> tuple[dict, str | None]:
    """event: 'captcha' | 'failure' | 'ok' | 'page'. Returns (new_health, pause_reason_or_None)."""
    h = _fresh(health)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    h["captchas"] = _prune(h["captchas"])
    reason = None
    if event == "captcha":
        h["captchas"].append(now)
        if len(h["captchas"]) >= CAPTCHA_PER_RUN:
            reason = f"{len(h['captchas'])} captchas in 24 h"
    elif event == "failure":
        h["consecutive_failures"] += 1
        if h["consecutive_failures"] >= FAILURES_IN_ROW:
            reason = f"{h['consecutive_failures']} failures in a row"
    elif event == "ok":
        h["consecutive_failures"] = 0
    if page_text:
        m = WARNING.search(page_text)
        if m:
            h["last_signal"] = m.group(0)
            reason = f"portal showed “{m.group(0)}”"
    if reason:
        h["paused_at"], h["pause_reason"] = now, reason
    return h, reason


def resume(health: dict | None) -> dict:
    h = _fresh(health)
    h["captchas"], h["consecutive_failures"], h["last_signal"] = [], 0, ""
    h.pop("paused_at", None); h.pop("pause_reason", None)
    return h
