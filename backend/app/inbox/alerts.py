"""Job-alert mails (LinkedIn, Naukri, Shine, Indeed, Wellfound…) are a discovery source,
not something for the user to answer. Every job link in them becomes a posting that goes
through scoring and the normal apply path on its own portal."""

from __future__ import annotations

import re
from urllib.parse import parse_qs, unquote, urlsplit

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.identity import canon_url
from app.db.models import EmailEvent, OAuthToken
from app.inbox import gmail_client
from app.portals.base import PostingData

NAVISH = re.compile(r"^(view|see|apply|apply now|easy apply|unsubscribe|manage|settings|help|more|view all|see all( jobs)?|"
                    r"view job|show more|open|here|click here|\d+( new)? jobs?)$", re.I)
REDIRECT_KEYS = ("url", "u", "redirect", "target", "dest", "destination", "link", "r")
# Boards without a dedicated adapter: their postings still enter the funnel and are applied to
# through the generic form filler (or handed over as a manual task when a login wall appears).
OTHER_BOARDS = {"hirist.com": "hirist", "instahyre.com": "instahyre", "foundit.in": "foundit", "cutshort.io": "cutshort",
                "iimjobs.com": "iimjobs", "glassdoor.co.in": "glassdoor", "glassdoor.com": "glassdoor", "internshala.com": "internshala"}
_EMBEDDED = re.compile(r"(https?(?::|%3A)(?:/|%2F){2}.+)", re.I)


def unwrap(href: str) -> str:
    """Follow one level of tracking redirect: the real link may sit in a query parameter or,
    URL-encoded, inside the path (postoffice.hirist.com/CL0/https%3A%2F%2F...)."""
    try:
        parts = urlsplit(href)
        q = parse_qs(parts.query)
    except ValueError:
        return href
    m = _EMBEDDED.search(parts.path[1:] if parts.path.startswith("/") else parts.path)
    if m and not parts.path.lower().startswith(("/http", "http")):
        inner = unquote(m.group(1))
        if inner.lower().startswith("http"):
            return inner
    for k in REDIRECT_KEYS:
        for v in q.get(k, []):
            v = unquote(v)
            if v.startswith("http"):
                return v
    return href


def _clean(url: str, key: str) -> str:
    source, _, ident = key.partition(":")
    if source == "linkedin":
        return f"https://www.linkedin.com/jobs/view/{ident}/"
    if source == "indeed":
        return f"https://www.indeed.com/viewjob?jk={ident}"
    u = urlsplit(url)
    return f"{u.scheme}://{u.netloc}{u.path}"


def extract_jobs(links: list[tuple[str, str]], sender: str = "", subject: str = "") -> list[PostingData]:
    """Pure. Keeps links whose canonical form names a portal job id; dedupes by that id."""
    out: list[PostingData] = []
    seen: set[str] = set()
    for href, text in links:
        url = unwrap(href)
        key = canon_url(url)
        source = key.split(":")[0] if ":" in key else ""
        if source not in ("linkedin", "naukri", "shine", "indeed", "wellfound"):
            host = urlsplit(url).netloc.lower().removeprefix("www.")
            source = next((v for k, v in OTHER_BOARDS.items() if host == k or host.endswith("." + k)), "")
            if not source:
                continue
            path = urlsplit(url).path.rstrip("/")
            ident = re.search(r"(\d{4,})(?:[^\d]*)$", path)
            if not ident or re.search(r"/(jobfeed|search|jobs?)/?$", path):
                continue  # listing pages, not postings
            key = f"{source}:{ident.group(1)}"
        if key in seen:
            continue
        seen.add(key)
        title = re.sub(r"\s+", " ", text or "").strip()
        if len(title) < 6 or len(title) > 140 or NAVISH.match(title):
            title = ""
        clean = _clean(url, key) if source in ("linkedin", "indeed") else f"{urlsplit(url).scheme}://{urlsplit(url).netloc}{urlsplit(url).path}"
        out.append(PostingData(source=source, url=clean, external_id=key.split(":", 1)[1], title=title, apply_url=clean,
                               easy_apply=source == "linkedin",
                               raw={"from_alert": sender[:120], "alert_subject": subject[:200]}))
    return out


async def discover_from_alerts(db: Session, user_id: int, tok: OAuthToken, rlog, days: int = 7, cap: int = 60) -> list[PostingData]:
    known = set(db.scalars(select(EmailEvent.message_id).where(EmailEvent.user_id == user_id)).all())
    mails = await gmail_client.fetch_alerts(tok, days, known)
    out: list[PostingData] = []
    seen: set[str] = set()
    for m in mails:
        jobs = extract_jobs(m.get("links", []), m.get("sender", ""), m.get("subject", ""))
        db.add(EmailEvent(user_id=user_id, message_id=m["id"], received_at=m.get("received_at"), sender=m.get("sender", "")[:500],
                          subject=m.get("subject", "")[:500], bucket="alert", confidence=1.0, needs_reply=False,
                          summary=f"{len(jobs)} job links mined into discovery"))
        for j in jobs:
            k = canon_url(j.url)
            if k in seen:
                continue
            seen.add(k)
            out.append(j)
    # Titles are often missing in alert HTML; the cycle fetches descriptions before scoring.
    rlog(f"mail alerts: {len(mails)} new alert mails, {len(out)} distinct job links")
    return out[:cap]


def title_company_from_page_title(source: str, page_title: str) -> tuple[str, str]:
    """Pure. Portals encode title and company in the <title>; formats verified from live pages
    are LinkedIn 'Company hiring Title in Location | LinkedIn' and Naukri 'Title - Company - Location | Naukri'."""
    t = re.sub(r"\s*[|·]\s*(LinkedIn|Naukri\.com|Naukri|Shine\.com|Shine|Indeed\.com|Indeed|Wellfound).*$", "", page_title or "", flags=re.I).strip()
    if source == "linkedin":
        m = re.match(r"(?P<company>.+?)\s+hiring\s+(?P<title>.+?)(?:\s+in\s+.+)?$", t, re.I)
        if m:
            return m.group("title").strip(), m.group("company").strip()
    parts = [p.strip() for p in re.split(r"\s+[-–]\s+", t) if p.strip()]
    if len(parts) >= 2:
        return parts[0][:140], parts[1][:120]
    return t[:140], ""


def reconcile_old_alerts(db: Session, user_id: int) -> int:
    """Earlier runs may have flagged noise (alert digests, unrelated mail, acknowledgements)
    as needing a reply. Only real recruiter mail may ask for the user's attention."""
    n = 0
    for ev in db.scalars(select(EmailEvent).where(EmailEvent.user_id == user_id, EmailEvent.needs_reply.is_(True))).all():
        if gmail_client.ALERT_SENDERS.search(ev.sender or ""):
            ev.bucket, ev.needs_reply, n = "alert", False, n + 1
        elif ev.bucket in ("alert", "unrelated", "acknowledgement"):
            ev.needs_reply, n = False, n + 1
    return n
