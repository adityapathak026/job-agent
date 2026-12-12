"""Wellfound (ex-AngelList Talent). Role/location listing pages and the in-site
application modal are [Suspected]."""

from __future__ import annotations

import re

from playwright.async_api import Page

from app.browser import humanize
from app.core.profile_schema import Profile
from app.portals import common
from app.portals.base import ApplyContext, ApplyResult, PortalAdapter, PostingData

EXTRACT_JS = r"""
() => {
  const links = [...document.querySelectorAll('a[href^="/jobs/"]')];
  const seen = new Set(); const jobs = [];
  for (const a of links) {
    const m = a.getAttribute('href').match(/^\/jobs\/(\d+)/);
    if (!m || seen.has(m[1])) continue;
    seen.add(m[1]);
    const card = a.closest('[data-test="StartupResult"], [class*=styles_component], li, div');
    const t = card ? card.innerText : a.innerText;
    const company = card ? ((card.querySelector('h2, [class*=startup] a, a[href^="/company/"]') || {}).innerText || '').trim() : '';
    jobs.push({ id: m[1], url: 'https://wellfound.com' + a.getAttribute('href').split('?')[0],
      title: a.innerText.trim().split('\n')[0], company,
      location: (t.match(/(Remote[^\n•]*|[A-Z][a-z]+, [A-Z][a-z]+)/) || [])[1] || '',
      salary: (t.match(/(₹|\$)[\d,.]+k?\s*[–-]\s*(₹|\$)?[\d,.]+k?/) || [])[0] || '',
      posted: (t.match(/(\d+\s*(?:d|w|mo|h)\s*ago|Posted[^\n]*)/i) || [])[1] || '' });
  }
  return { onPage: jobs.length, jobs };
}
"""


class Wellfound(PortalAdapter):
    name = "wellfound"
    login_url = "https://wellfound.com/login"
    home_url = "https://wellfound.com/jobs"

    async def is_logged_in(self, page: Page) -> bool:
        await page.goto(self.home_url, wait_until="domcontentloaded")
        await humanize.pause(1.5, 3)
        return "/login" not in page.url and await page.locator("a[href*='/jobs'], [data-test='Navigation']").count() > 0

    def search_url(self, role: str, prof: Profile) -> str:
        slug = re.sub(r"[^a-z0-9]+", "-", role.lower()).strip("-")
        loc = prof.preferences.search_location.lower()
        loc_slug = "remote" if "remote" in [w.lower() for w in prof.preferences.work_mode] and len(prof.preferences.work_mode) == 1 \
            else re.sub(r"[^a-z0-9]+", "-", loc).strip("-") or "india"
        return f"https://wellfound.com/role/l/{slug}/{loc_slug}"

    async def search(self, page: Page, profile: Profile, limit_per_role: int = 20) -> list[PostingData]:
        out, seen = [], set()
        for role in profile.preferences.target_roles:
            await page.goto(self.search_url(role, profile), wait_until="domcontentloaded")
            await humanize.pause(3, 5)
            for _ in range(3):  # infinite scroll
                await page.mouse.wheel(0, 2500)
                await humanize.pause(1, 2)
            data = await page.evaluate(EXTRACT_JS)
            for j in data.get("jobs", [])[:limit_per_role]:
                if j["id"] in seen or not j.get("title"):
                    continue
                seen.add(j["id"])
                out.append(PostingData(source=self.name, url=j["url"], external_id=j["id"], title=j["title"],
                                       company=j.get("company", ""), location=j.get("location", ""),
                                       salary=j.get("salary", ""), posted=j.get("posted", ""),
                                       raw={"query": role, **j}))
            await humanize.pause(2, 4)
        return out

    async def fetch_description(self, page: Page, posting: PostingData) -> str:
        await page.goto(posting.url, wait_until="domcontentloaded")
        await humanize.pause(2, 3)
        loc = page.locator("[class*=description], [data-test='JobDescription'], main").first
        if await loc.count():
            try:
                return (await loc.inner_text(timeout=5000)).strip()[:12000]
            except Exception:
                pass
        return ""

    async def apply(self, page: Page, posting: PostingData, ctx: ApplyContext) -> ApplyResult:
        answers: dict = {}
        if posting.url not in page.url:
            await page.goto(posting.url, wait_until="domcontentloaded")
            await humanize.pause(2, 3)
        body = await common.page_text(page)
        if common.CLOSED_RE.search(body) or re.search(r"no longer (hiring|active)", body, re.I):
            return ApplyResult("expired", "closed")
        if re.search(r"\bApplied\b|You applied", body):
            return ApplyResult("skipped", "already applied on Wellfound")
        btn = page.get_by_role("button", name=re.compile(r"^Apply", re.I)).first
        if not await btn.count():
            ext = page.locator("a[href*='apply'], a:has-text('Apply on')").first
            if await ext.count():
                return ApplyResult("external", "external apply link", external_url=await ext.get_attribute("href") or "")
            return ApplyResult("failed", "no Apply button")
        await btn.click()
        await humanize.pause(2, 3)
        for _ in range(6):
            p = await common.probe(page)
            nh = await common.fill_from_probe(page, p, ctx, answers)
            if nh:
                nh.evidence.append(await common.evidence(page, ctx, "needs-human"))
                return nh
            btns = p.get("buttons") or {}
            if btns.get("submit") or await page.get_by_role("button", name=re.compile(r"Send application|Submit application", re.I)).count():
                ev_before = await common.evidence(page, ctx, "before-submit")
                p, blocks, warns = await common.run_gate(page, ctx, require_submit=False)
                if blocks:
                    outcome = "dry_run" if any(b.startswith("dry_run") for b in blocks) else "skipped"
                    return ApplyResult(outcome, "; ".join(blocks)[:300], evidence=[ev_before], answers=answers, blocks=blocks, warns=warns)
                await common.click_text(page, r"Send application|Submit application|^Apply$")
                await humanize.pause(2.5, 4)
                ev_after = await common.evidence(page, ctx, "after-submit")
                if common.CONFIRM_RE.search(await common.page_text(page)) or re.search(r"\bApplied\b", await common.page_text(page)):
                    return ApplyResult("applied", "confirmation seen", evidence=[ev_before, ev_after], answers=answers, warns=warns)
                return ApplyResult("incomplete", "no confirmation seen", evidence=[ev_before, ev_after], answers=answers)
            if not await common.click_text(page, r"^(Next|Continue)"):
                break
            await humanize.pause(1.5, 3)
        return ApplyResult("failed", "could not reach submit", answers=answers)
