"""Discovery through public ATS job-board APIs for the companies a user watches.
These endpoints are unauthenticated and stable (they power the companies' own career
pages), so they are the cheapest and most reliable source the agent has."""

from __future__ import annotations

import html
import logging
import re

import httpx

from app.portals.base import PostingData

log = logging.getLogger(__name__)


def _strip(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def _matches(title: str, roles: list[str]) -> bool:
    t = title.lower()
    words = {w for r in roles for w in re.findall(r"[a-z]+", r.lower()) if len(w) > 2}
    strong = {w for w in words if w not in ("engineer", "developer", "senior", "lead", "software")}
    return any(w in t for w in strong) or any(r.lower() in t for r in roles)


async def greenhouse(token: str, roles: list[str]) -> list[PostingData]:
    url = f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true"
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.get(url)
    if r.status_code != 200:
        return []
    out = []
    for j in r.json().get("jobs", []):
        if not _matches(j.get("title", ""), roles):
            continue
        out.append(PostingData(source="greenhouse", url=j.get("absolute_url", ""), external_id=str(j.get("id")),
                               title=j.get("title", ""), company=token,
                               location=(j.get("location") or {}).get("name", ""),
                               posted=j.get("updated_at", "")[:10], description=_strip(j.get("content", ""))[:12000],
                               apply_url=j.get("absolute_url", ""), raw={"board": token}))
    return out


async def lever(token: str, roles: list[str]) -> list[PostingData]:
    url = f"https://api.lever.co/v0/postings/{token}?mode=json"
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.get(url)
    if r.status_code != 200:
        return []
    out = []
    for j in r.json():
        if not _matches(j.get("text", ""), roles):
            continue
        cats = j.get("categories") or {}
        out.append(PostingData(source="lever", url=j.get("hostedUrl", ""), external_id=j.get("id", ""),
                               title=j.get("text", ""), company=token, location=cats.get("location", ""),
                               description=_strip(j.get("descriptionPlain") or j.get("description", ""))[:12000],
                               apply_url=j.get("applyUrl", ""), raw={"board": token, "team": cats.get("team", "")}))
    return out


async def ashby(token: str, roles: list[str]) -> list[PostingData]:
    url = f"https://api.ashbyhq.com/posting-api/job-board/{token}?includeCompensation=true"
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.get(url)
    if r.status_code != 200:
        return []
    out = []
    for j in r.json().get("jobs", []):
        if not _matches(j.get("title", ""), roles) or not j.get("isListed", True):
            continue
        comp = (j.get("compensation") or {}).get("compensationTierSummary", "")
        out.append(PostingData(source="ashby", url=j.get("jobUrl", ""), external_id=j.get("id", ""),
                               title=j.get("title", ""), company=token, location=j.get("location", ""),
                               salary=comp or "", posted=(j.get("publishedAt") or "")[:10],
                               description=_strip(j.get("descriptionPlain") or j.get("descriptionHtml", ""))[:12000],
                               apply_url=j.get("applyUrl", ""), raw={"board": token}))
    return out


async def discover_boards(companies: list[str], roles: list[str]) -> list[PostingData]:
    """Try every ATS for each watched company slug; most companies exist on exactly one."""
    out = []
    for company in companies:
        slug = re.sub(r"[^a-z0-9-]", "", company.lower().replace(" ", "-"))
        for fn in (greenhouse, lever, ashby):
            try:
                rows = await fn(slug, roles)
            except Exception as e:
                log.debug("%s %s: %s", fn.__name__, slug, e)
                continue
            if rows:
                for r in rows:
                    r.company = company
                out.extend(rows)
                break
    return out
