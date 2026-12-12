"""Indeed (India). Selectors and the Indeed Apply (smartapply) multi-step flow are
[Suspected] — written from the current public markup, to be promoted on first run.
Indeed sits behind Cloudflare; a challenge page becomes a `captcha` HumanTask."""

from __future__ import annotations

import re
from urllib.parse import quote

from playwright.async_api import Page

from app.browser import humanize
from app.core.profile_schema import Profile
from app.portals import common
from app.portals.base import ApplyContext, ApplyResult, PortalAdapter, PostingData

EXTRACT_JS = r"""
() => {
  const cards = [...document.querySelectorAll('div.job_seen_beacon, li div.cardOutline, [data-testid="slider_item"]')];
  const q = (el, s) => { const n = el.querySelector(s); return n ? n.innerText.trim() : ''; };
  return { onPage: cards.length, jobs: cards.map((c) => {
    const a = c.querySelector('a.jcs-JobTitle, h2.jobTitle a, a[data-jk]');
    return {
      jk: a ? (a.getAttribute('data-jk') || (a.href.match(/jk=([0-9a-f]+)/) || [])[1] || '') : '',
      title: a ? a.innerText.trim() : '',
      company: q(c, '[data-testid="company-name"], .companyName'),
      location: q(c, '[data-testid="text-location"], .companyLocation'),
      salary: q(c, '.salary-snippet-container, [data-testid="attribute_snippet_testid"]'),
      posted: q(c, '[data-testid="myJobsStateDate"], .date'),
      easyApply: /Easily apply|Indeed Apply/i.test(c.innerText || ''),
      snippet: q(c, '.job-snippet, [data-testid="jobsnippet_footer"]'),
    };
  }) };
}
"""
CHALLENGE_RE = re.compile(r"verify you are human|additional verification required|cf-challenge|just a moment", re.I)


class Indeed(PortalAdapter):
    name = "indeed"
    login_url = "https://secure.indeed.com/auth"
    public_search = True  # search pages render without a session
    home_url = "https://in.indeed.com/"

    async def is_logged_in(self, page: Page) -> bool:
        await page.goto("https://myjobs.indeed.com/applied", wait_until="domcontentloaded")
        await humanize.pause(1.5, 3)
        if CHALLENGE_RE.search(await common.page_text(page)):
            return False
        return "secure.indeed.com" not in page.url and "/auth" not in page.url

    def search_url(self, role: str, prof: Profile) -> str:
        loc = prof.preferences.search_location
        return (f"https://in.indeed.com/jobs?q={quote(role)}&l={quote(loc)}"
                f"&fromage={min(prof.preferences.posted_within_days, 14)}&sort=date")

    async def search(self, page: Page, profile: Profile, limit_per_role: int = 15) -> list[PostingData]:
        out, seen = [], set()
        for role in profile.preferences.target_roles:
            await page.goto(self.search_url(role, profile), wait_until="domcontentloaded")
            await humanize.pause(3, 5)
            if CHALLENGE_RE.search(await common.page_text(page)):
                raise PermissionError("indeed challenge page (captcha)")
            data = await page.evaluate(EXTRACT_JS)
            for j in data.get("jobs", [])[:limit_per_role]:
                if not j.get("jk") or j["jk"] in seen or not j.get("title"):
                    continue
                seen.add(j["jk"])
                out.append(PostingData(source=self.name, url=f"https://in.indeed.com/viewjob?jk={j['jk']}",
                                       external_id=j["jk"], title=j["title"], company=j.get("company", ""),
                                       location=j.get("location", ""), salary=j.get("salary", ""),
                                       posted=j.get("posted", ""), easy_apply=bool(j.get("easyApply")),
                                       description=j.get("snippet", ""), raw={"query": role, **j}))
            await humanize.pause(3, 6)
        return out

    async def fetch_description(self, page: Page, posting: PostingData) -> str:
        await page.goto(posting.url, wait_until="domcontentloaded")
        await humanize.pause(2, 3.5)
        loc = page.locator("#jobDescriptionText").first
        if await loc.count():
            try:
                return (await loc.inner_text(timeout=5000)).strip()[:12000]
            except Exception:
                pass
        return posting.description

    async def apply(self, page: Page, posting: PostingData, ctx: ApplyContext) -> ApplyResult:
        answers: dict = {}
        if "jk=" + posting.external_id not in page.url:
            await page.goto(posting.url, wait_until="domcontentloaded")
            await humanize.pause(2, 3.5)
        body = await common.page_text(page)
        if CHALLENGE_RE.search(body):
            return ApplyResult("needs_human", "indeed challenge page", pending_question={"question": "captcha", "options": []})
        if common.CLOSED_RE.search(body) or re.search(r"This job has expired", body, re.I):
            return ApplyResult("expired", "expired")
        if re.search(r"\bApplied\b|You've applied", body):
            return ApplyResult("skipped", "already applied on Indeed")

        apply_btn = page.locator("#indeedApplyButton, button[aria-label*='Apply now'], [data-testid='indeedApplyButton']").first
        if not await apply_btn.count():
            ext = page.locator("button[aria-label*='company site'], a[aria-label*='company site'], #applyButtonLinkContainer a").first
            if await ext.count():
                href = await ext.get_attribute("href") or ""
                if not href:
                    try:
                        async with page.context.expect_page(timeout=8000) as np_:
                            await ext.click()
                        np = await np_.value
                        await np.wait_for_load_state("domcontentloaded")
                        href = np.url
                        await np.close()
                    except Exception:
                        pass
                return ApplyResult("external", "apply on company site", external_url=href)
            return ApplyResult("failed", "no apply control found")

        await apply_btn.click()
        await humanize.pause(3, 5)
        # smartapply opens in the same tab or a new one.
        target = page
        for pg in page.context.pages:
            if "smartapply.indeed.com" in pg.url:
                target = pg
        for step in range(12):
            p = await common.probe(target)
            if p.get("captcha"):
                ev = await common.evidence(target, ctx, "captcha")
                return ApplyResult("needs_human", "captcha in apply flow", evidence=[ev],
                                   pending_question={"question": "captcha", "options": []})
            nh = await common.fill_from_probe(target, p, ctx, answers)
            if nh:
                nh.evidence.append(await common.evidence(target, ctx, "needs-human"))
                return nh
            btns = p.get("buttons") or {}
            txt_btns = [b.lower() for b in (btns.get("submit") or [])]
            if any("submit" in b for b in txt_btns) or await target.get_by_role("button", name=re.compile(r"Submit your application", re.I)).count():
                ev_before = await common.evidence(target, ctx, "before-submit")
                p, blocks, warns = await common.run_gate(target, ctx, require_submit=False)
                if blocks:
                    outcome = "dry_run" if any(b.startswith("dry_run") for b in blocks) else "skipped"
                    return ApplyResult(outcome, "; ".join(blocks)[:300], evidence=[ev_before], answers=answers,
                                       blocks=blocks, warns=warns)
                await common.click_text(target, r"Submit your application|^Submit$")
                await humanize.pause(3, 5)
                ev_after = await common.evidence(target, ctx, "after-submit")
                if common.CONFIRM_RE.search(await common.page_text(target)) or re.search(r"application submitted|Your application has been submitted", await common.page_text(target), re.I):
                    return ApplyResult("applied", "confirmation seen", evidence=[ev_before, ev_after], answers=answers, warns=warns)
                return ApplyResult("incomplete", "submitted but no confirmation", evidence=[ev_before, ev_after], answers=answers)
            if not await common.click_text(target, r"^(Continue|Next|Review your application|Review)"):
                ev = await common.evidence(target, ctx, "stuck")
                return ApplyResult("failed", "no Continue/Submit control", evidence=[ev], answers=answers)
            await humanize.pause(1.5, 3)
        return ApplyResult("failed", "exceeded 12 steps", answers=answers)

    async def applied_status(self, page: Page) -> list[dict]:
        await page.goto("https://myjobs.indeed.com/applied", wait_until="domcontentloaded")
        await humanize.pause(2, 3)
        return await page.evaluate(r"""
          () => [...document.querySelectorAll('[data-testid*="job-card"], li')].map((c) => {
            const a = c.querySelector('a[href*="viewjob"], a[href*="jk="]');
            if (!a) return null;
            const t = c.innerText || '';
            return { url: a.href, title: a.innerText.trim(), company: (t.split('\n')[1] || '').trim(),
                     status: (t.match(/(Applied|Viewed by employer|Not selected|Interviewing|Hired|Rejected)[^\n]*/i) || [])[0] || '' };
          }).filter(Boolean)
        """)
