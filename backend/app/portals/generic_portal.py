"""A portal the user added themselves: any job board with a search URL.

Discovery is heuristic (links that look like job postings on the results page) and apply
goes through the generic form filler, so every custom portal is Suspected until a
supervised run promotes it. It never asserts anything the form filler would not."""

from __future__ import annotations

import re
from urllib.parse import parse_qsl, quote_plus, urlencode, urljoin, urlsplit, urlunsplit

from playwright.async_api import Page

from app.browser import humanize
from app.core.profile_schema import Profile
from app.portals import common
from app.portals.ats.generic_form import apply_generic
from app.portals.base import ApplyContext, ApplyResult, PortalAdapter, PostingData

JOBISH_URL = re.compile(r"/(job|jobs|career|careers|position|positions|opening|openings|vacanc(y|ies)|opportunit(y|ies)|"
                        r"requisition|posting|postings|listing|listings|recruit|jd|role|roles)([/-]|$)|"
                        r"[?&](job|jobid|job_id|id|jk|rid|req|posting)=|/\d{5,}", re.I)
NAVISH_TEXT = re.compile(r"^(sign ?in|log ?in|log ?out|register|sign ?up|about( us)?|contact( us)?|privacy|terms|help|"
                         r"faq|blog|home|next|previous|prev|more|see all|view all|load more|page \d+|\d+|"
                         r"apply|save|share|filter|sort|search|back|skip|menu)$", re.I)
LOGGED_OUT_LINK = re.compile(r"^(sign ?in|log ?in|login)$", re.I)
_TRACKING = ("utm_", "ref", "refid", "trk", "trackingid", "src", "source", "fbclid", "gclid")

LINKS_JS = r"""
() => {
  const hint = /job|card|listing|result|vacanc|posting|opening|position|srp|tuple/i;
  const out = [];
  for (const a of document.querySelectorAll('a[href]')) {
    const r = a.getBoundingClientRect();
    if (!r.width || !r.height) continue;
    const text = (a.innerText || a.textContent || '').trim();
    const box = a.closest('li, article, tr, [class*=job], [class*=card], [class*=result], [class*=listing], [class*=tuple], div');
    const cls = box ? ((box.className || '') + ' ' + (box.id || '')) : '';
    out.push({ href: a.href, text: text.slice(0, 200),
               context: box ? (box.innerText || '').trim().slice(0, 500) : '',
               hint: hint.test(cls) });
    if (out.length > 600) break;
  }
  return out;
}
"""


def canonical(href: str) -> str:
    try:
        u = urlsplit(href)
    except ValueError:
        return href
    q = [(k, v) for k, v in parse_qsl(u.query, keep_blank_values=False)
         if not k.lower().startswith(_TRACKING)]
    return urlunsplit((u.scheme.lower(), u.netloc.lower(), u.path.rstrip("/"), urlencode(q), ""))


def _company_from(context: str, title: str) -> str:
    for line in (l.strip() for l in context.splitlines()):
        if not line or line == title or title in line and len(line) < len(title) + 4:
            continue
        if len(line) < 2 or len(line) > 60:
            continue
        if re.search(r"\d|ago|₹|\$|lakh|lpa|apply|save|new|remote|hybrid|full[- ]time|part[- ]time", line, re.I):
            continue
        return line
    return ""


def pick_job_links(anchors: list[dict], results_url: str, limit: int = 25) -> list[dict]:
    """Keep anchors that plausibly open one posting. Pure, so it is unit-testable.
    Returns [{url, title, company, snippet}] in page order, deduped by canonical URL."""
    base_key = canonical(results_url)
    seen: set[str] = set()
    out: list[dict] = []
    for a in anchors:
        href = urljoin(results_url, a.get("href") or "")
        if not href.startswith("http") or canonical(href) == base_key or "#" in href.split("?")[0][-1:]:
            continue
        text = re.sub(r"\s+", " ", a.get("text") or "").strip()
        title = text.splitlines()[0][:140] if text else ""
        if len(title) < 6 or NAVISH_TEXT.match(title):
            continue
        if not (JOBISH_URL.search(href) or a.get("hint")):
            continue
        key = canonical(href)
        if key in seen:
            continue
        seen.add(key)
        out.append({"url": href, "title": title, "company": _company_from(a.get("context") or "", title),
                    "snippet": (a.get("context") or "")[:300]})
        if len(out) >= limit:
            break
    return out


class GenericPortal(PortalAdapter):
    public_search = True  # dry runs can exercise discovery before any login

    def __init__(self, row):
        self.name = row.name
        self.label = row.label or row.name
        self.search_url = row.search_url
        self.login_url = row.login_url or ""
        u = urlsplit(self.search_url)
        self.home_url = f"{u.scheme}://{u.netloc}/"

    def _results_url(self, role: str, location: str) -> str:
        return self.search_url.replace("{query}", quote_plus(role)).replace("{location}", quote_plus(location))

    async def is_logged_in(self, page: Page) -> bool:
        if not self.login_url:
            return True  # public board: nothing to log in to
        await page.goto(self.home_url, wait_until="domcontentloaded")
        await humanize.pause(1.5, 2.5)
        if await page.locator("input[type=password]:visible").count():
            return False
        return not await page.get_by_role("link", name=LOGGED_OUT_LINK).count()

    async def search(self, page: Page, profile: Profile, limit_per_role: int = 25) -> list[PostingData]:
        out: list[PostingData] = []
        seen: set[str] = set()
        for role in profile.preferences.target_roles[:4]:
            url = self._results_url(role, profile.preferences.search_location)
            await page.goto(url, wait_until="domcontentloaded")
            await humanize.pause(2, 3.5)
            try:
                await page.mouse.wheel(0, 1600)
                await humanize.pause(1, 2)
            except Exception:
                pass
            anchors = await page.evaluate(LINKS_JS)
            for j in pick_job_links(anchors, page.url, limit_per_role):
                key = canonical(j["url"])
                if key in seen:
                    continue
                seen.add(key)
                out.append(PostingData(source=self.name, url=j["url"], title=j["title"], company=j["company"],
                                       apply_url=j["url"], raw={"portal_label": self.label, "snippet": j["snippet"],
                                                                "query": role}))
            await humanize.pause(2, 4)
        return out

    async def fetch_description(self, page: Page, posting: PostingData) -> str:
        await page.goto(posting.url, wait_until="domcontentloaded")
        await humanize.pause(1.5, 2.5)
        return (await common.page_text(page))[:12000]

    async def apply(self, page: Page, posting: PostingData, ctx: ApplyContext) -> ApplyResult:
        return await apply_generic(page, posting.apply_url or posting.url, ctx, ctx.facts)
