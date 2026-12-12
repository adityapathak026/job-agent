"""Posting identity. Ported from the job-hunt skill's tracker.py and extended to every
source the agent now covers.

Two axes, both needed:
  * url_key  — canonical job id. Portals append per-session tracking to every link, so
               the raw URL is useless as an identity; the numeric/uuid id survives.
  * role_key — company + seniority-stripped title, so "Frontend Developer" and
               "Sr. Frontend Developer" at one company collapse into one application.
               Re-applying across those reads as spam to a recruiter."""

from __future__ import annotations

import re
from urllib.parse import parse_qs, urlsplit

JUNK_PARAMS = re.compile(
    r"^(utm_|ref|refId|trackingId|trk|src|source|position|pageNum|origin|eBP|"
    r"alternateChannel|gh_src|lever-source|ashby_jid|from|vjk|advn|sjdu|tk)", re.I)

_UUID = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"


def canon_url(url: str | None) -> str:
    if not url:
        return ""
    try:
        parts = urlsplit(url.strip())
    except ValueError:
        return url.strip().lower()
    host = parts.netloc.lower().removeprefix("www.")
    path = parts.path.rstrip("/")
    q = parse_qs(parts.query)

    def first(k):
        v = q.get(k)
        return v[0] if v else None

    if "linkedin.com" in host:
        m = re.search(r"/jobs/view/(?:[^/]*-)?(\d+)", path) or re.search(r"(\d{8,})", path)
        if m:
            return f"linkedin:{m.group(1)}"
        if first("currentJobId"):
            return f"linkedin:{first('currentJobId')}"
    if "naukri.com" in host:
        m = re.search(r"-(\d{6,})$", path)
        if m:
            return f"naukri:{m.group(1)}"
    if "shine.com" in host:
        m = re.search(r"/(\d{5,})$", path)
        if m:
            return f"shine:{m.group(1)}"
    if "indeed." in host:
        jk = first("jk") or first("vjk")
        if jk:
            return f"indeed:{jk}"
        m = re.search(r"/job/[^/]*?([0-9a-f]{16})$", path)
        if m:
            return f"indeed:{m.group(1)}"
    if "wellfound.com" in host or "angel.co" in host:
        m = re.search(r"/jobs/(\d+)", path)
        if m:
            return f"wellfound:{m.group(1)}"
    if "greenhouse.io" in host:
        m = re.search(r"/jobs/(\d+)", path)
        if m:
            return f"greenhouse:{m.group(1)}"
        if first("gh_jid"):
            return f"greenhouse:{first('gh_jid')}"
    if "lever.co" in host:
        m = re.search(f"/({_UUID})", path, re.I)
        if m:
            return f"lever:{m.group(1).lower()}"
    if "ashbyhq.com" in host:
        m = re.search(f"/({_UUID})", path, re.I)
        if m:
            return f"ashby:{m.group(1).lower()}"
    if "myworkdayjobs.com" in host or "myworkdaysite.com" in host:
        m = re.search(r"_([A-Za-z]*[-_]?\d{3,})$", path) or re.search(r"/job/[^/]+/([^/]+)$", path)
        if m:
            return f"workday:{host.split('.')[0]}:{m.group(1)}"

    kept = [f"{k}={v[0]}" for k, v in q.items() if not JUNK_PARAMS.match(k)]
    return f"{host}{path}" + (f"?{'&'.join(sorted(kept))}" if kept else "")


def norm_text(s: str | None) -> str:
    if not s:
        return ""
    s = s.lower()
    s = re.sub(r"\b(pvt|private|ltd|limited|inc|llc|llp|corp|co|technologies|technology|"
               r"solutions|labs|india|software|systems|group|global)\b", " ", s)
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return " ".join(s.split())


_SENIORITY = re.compile(
    r"\b(sr|senior|jr|junior|lead|staff|principal|associate|i|ii|iii|iv|1|2|3|4|l1|l2|l3|"
    r"engineer|developer|dev|specialist|programmer)\b")


def role_key(company: str | None, title: str | None) -> str:
    t = _SENIORITY.sub(" ", norm_text(title))
    t = " ".join(sorted(set(t.split())))
    return f"{norm_text(company)}|{t}"


def source_of(url: str) -> str:
    """Best-effort source label from a URL (used when a posting arrives via a link)."""
    key = canon_url(url)
    return key.split(":", 1)[0] if ":" in key and not key.startswith("http") else "web"
