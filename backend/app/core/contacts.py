"""Recruiter contact addresses inside a posting. Portal and ATS notification senders are
excluded: mailing those is noise at best and a spam report at worst."""

from __future__ import annotations

import re

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
_NEVER_LOCAL = re.compile(r"^(no-?reply|do-?not-?reply|donotreply|noreply|notifications?|alerts?|mailer-daemon|"
                          r"postmaster|support|privacy|legal|unsubscribe|abuse|security|press|billing|info)[-._]?",
                          re.I)
_NEVER_DOMAIN = re.compile(r"(linkedin|naukri|shine|indeed|wellfound|angel|glassdoor|monster|greenhouse|lever|"
                           r"ashbyhq|myworkday|smartrecruiters|bamboohr|jobvite|icims|example|sentry|w3|"
                           r"googleapis|schema)\.", re.I)
_IMAGE_TLD = re.compile(r"\.(png|jpe?g|gif|svg|webp)$", re.I)


def extract_emails(text: str) -> list[str]:
    out: list[str] = []
    for raw in EMAIL_RE.findall(text or ""):
        addr = raw.strip(".").lower()
        local, _, domain = addr.partition("@")
        if _IMAGE_TLD.search(domain) or _NEVER_DOMAIN.search(domain + ".") or _NEVER_LOCAL.match(local):
            continue
        if addr not in out:
            out.append(addr)
    return out[:5]
