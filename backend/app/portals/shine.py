"""Shine. Search path [Confirmed]; cards re-derived 2026-12-12 after a redesign
(article[class*=result-card_card]). Meta spans are classified by content shape. The apply
flow is [Suspected]."""

from __future__ import annotations

import re

from playwright.async_api import Page

from app.browser import humanize
from app.core.profile_schema import Profile
from app.portals import common
from app.portals.base import ApplyContext, ApplyResult, PortalAdapter, PostingData

EXTRACT_JS = r"""
() => {
  // Redesigned 2026: <article class="result-card_card__*"> with hashed CSS-module classes.
  // Match on the stable prefix; classify meta spans by content shape (exp / salary / location).
  const cards = [...document.querySelectorAll('article[class*=result-card_card], .jdbigCard')];
  const q = (el, s) => { const n = el.querySelector(s); return n ? n.innerText.trim() : ''; };
  return { onPage: cards.length, jobs: cards.map((c) => {
    const a = c.querySelector('[class*=result-card_role] a, a[href*="/jobs/"]');
    const metas = [...c.querySelectorAll('[class*=result-card_meta-text], [class*=bigCardCenterListExp]')].map((s) => s.innerText.trim()).filter(Boolean);
    let experience = '', salary = '', location = '';
    for (const s of metas) {
      if (/\d+\s*(to|-)\s*\d+\s*Yrs|\d+\+?\s*Yrs/i.test(s) && !experience) experience = s;
      else if (/LPA|Lacs|Lakh|₹/i.test(s) && !salary) salary = s;
      else if (!location) location = s;
    }
    return {
      url: a ? a.href.split('?')[0] : '', title: a ? a.innerText.trim() : '',
      company: q(c, '[class*=result-card_company], .jdTruncationCompany'),
      experience, salary, location,
      posted: q(c, '[class*=result-card_posted], [class*=postedData]'),
      skills: [...c.querySelectorAll('[class*=result-card_skills-item], li')].map((l) => l.innerText.replace(/^·\s*/, '').trim()).filter((t) => t && t.length < 40),
    };
  }) };
}
"""


class Shine(PortalAdapter):
    name = "shine"
    login_url = "https://www.shine.com/myshine/login/"
    public_search = True  # search pages render without a session
    home_url = "https://www.shine.com/myshine/"

    async def is_logged_in(self, page: Page) -> bool:
        await page.goto(self.home_url, wait_until="domcontentloaded")
        await humanize.pause(1, 2)
        return "/login" not in page.url and "myshine" in page.url

    def search_url(self, role: str, prof: Profile) -> str:
        slug = re.sub(r"[^a-z0-9]+", "-", role.lower()).strip("-")
        loc = prof.preferences.search_location.lower()
        loc_slug = "" if loc in ("india", "any", "") else "-in-" + re.sub(r"[^a-z0-9]+", "-", loc).strip("-")
        return f"https://www.shine.com/job-search/{slug}-jobs{loc_slug}"

    async def search(self, page: Page, profile: Profile, limit_per_role: int = 20) -> list[PostingData]:
        out, seen = [], set()
        for role in profile.preferences.target_roles:
            await page.goto(self.search_url(role, profile), wait_until="domcontentloaded")
            await humanize.pause(2.5, 4)
            data = await page.evaluate(EXTRACT_JS)
            for j in data.get("jobs", [])[:limit_per_role]:
                if not j.get("url") or j["url"] in seen or not j.get("title"):
                    continue
                seen.add(j["url"])
                m = re.search(r"/(\d{5,})/?(?:\?|$)", j["url"])
                out.append(PostingData(source=self.name, url=j["url"], external_id=m.group(1) if m else "",
                                       title=j["title"], company=j.get("company", ""),
                                       location=j.get("location", ""), salary=j.get("salary", ""),
                                       experience=j.get("experience", ""), posted=j.get("posted", ""),
                                       skills=j.get("skills", []), raw={"query": role, **j}))
            await humanize.pause(2, 4)
        return out

    async def fetch_description(self, page: Page, posting: PostingData) -> str:
        await page.goto(posting.url, wait_until="domcontentloaded")
        await humanize.pause(1.5, 3)
        loc = page.locator("[class*=jobDescription], [class*=JobDesc], [class*=description], #jobDescription").first
        if await loc.count():
            try:
                return (await loc.inner_text(timeout=5000)).strip()[:12000]
            except Exception:
                pass
        return posting.description

    async def apply(self, page: Page, posting: PostingData, ctx: ApplyContext) -> ApplyResult:
        if page.url.split("?")[0] != posting.url.split("?")[0]:
            await page.goto(posting.url, wait_until="domcontentloaded")
            await humanize.pause(1.5, 3)
        body = await common.page_text(page)
        if common.CLOSED_RE.search(body):
            return ApplyResult("expired", "posting closed")
        if re.search(r"Already Applied|You have applied", body, re.I):
            return ApplyResult("skipped", "already applied on Shine")
        ev_before = await common.evidence(page, ctx, "before-submit")
        if ctx.gate.mode == "dry_run":
            return ApplyResult("dry_run", "dry_run: would click Apply", evidence=[ev_before])
        if ctx.gate.mode == "approve_each" and not ctx.gate.approved_by_human:
            return ApplyResult("skipped", "approve_each: waiting for human approval", evidence=[ev_before])
        if ctx.gate.applied_today >= ctx.gate.daily_cap:
            return ApplyResult("skipped", "daily-cap reached", evidence=[ev_before])
        btn = page.locator("[class*=result-card_apply], [class*=jobApplyBtn], button:has-text('Apply Now'), button:has-text('Apply')").first
        if not await btn.count():
            return ApplyResult("failed", "no Apply button")
        await btn.click()
        await humanize.pause(2.5, 4)
        # Some postings redirect to the employer's site.
        if "shine.com" not in page.url:
            return ApplyResult("external", "redirected off-site", external_url=page.url, evidence=[ev_before])
        # A short questionnaire modal may appear.
        answers: dict = {}
        for _ in range(6):
            p = await common.probe(page)
            if not p.get("inModal") and not p.get("fields"):
                break
            nh = await common.fill_from_probe(page, p, ctx, answers)
            if nh:
                nh.evidence.append(ev_before)
                return nh
            if not await common.click_text(page, r"^(Submit|Apply|Continue|Next)"):
                break
            await humanize.pause(1.5, 3)
        ev_after = await common.evidence(page, ctx, "after-submit")
        txt = await common.page_text(page)
        if common.CONFIRM_RE.search(txt):
            return ApplyResult("applied", "confirmation seen", evidence=[ev_before, ev_after], answers=answers)
        return ApplyResult("incomplete", "clicked Apply but no confirmation text seen",
                           evidence=[ev_before, ev_after], answers=answers)
