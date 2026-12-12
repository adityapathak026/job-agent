"""Classify an off-site apply link by its ATS. Workday needs a per-company account
with a password, which the gate blocks, so it is detected only to hand off cleanly."""

from __future__ import annotations

import re
from urllib.parse import urlsplit

PATTERNS = {
    "greenhouse": r"greenhouse\.io",
    "lever": r"jobs\.lever\.co",
    "ashby": r"ashbyhq\.com",
    "workday": r"myworkdayjobs\.com|myworkdaysite\.com",
    "smartrecruiters": r"smartrecruiters\.com",
    "bamboohr": r"bamboohr\.com",
    "jobvite": r"jobvite\.com",
    "icims": r"icims\.com",
    "successfactors": r"successfactors\.(com|eu)",
    "taleo": r"taleo\.net",
}


def detect(url: str) -> str:
    try:
        host = urlsplit(url).netloc.lower()
    except ValueError:
        return "unknown"
    for name, pat in PATTERNS.items():
        if re.search(pat, host):
            return name
    return "generic"


def board_token(url: str, ats: str) -> str:
    """The company slug inside an ATS URL (e.g. greenhouse 'acme' in boards.greenhouse.io/acme/jobs/1)."""
    path = [p for p in urlsplit(url).path.split("/") if p]
    if ats in ("greenhouse", "lever", "ashby") and path:
        return path[0]
    if ats == "workday":
        return urlsplit(url).netloc.split(".")[0]
    return ""
