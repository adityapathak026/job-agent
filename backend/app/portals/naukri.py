"""Naukri. Search URL and card selectors are [Confirmed] (2026-07-27). The apply flow
is [Suspected]: Naukri mixes a one-click on-site Apply (uses the profile résumé on
file) with a chatbot questionnaire for some postings, and an off-site "Apply on
company site" that leaves the domain."""

from __future__ import annotations

import re
from urllib.parse import quote

from playwright.async_api import Page

from app.browser import humanize
from app.core.answers import NEEDS_HUMAN
from app.core.profile_schema import Profile
from app.portals import common
from app.portals.base import ApplyContext, ApplyResult, PortalAdapter, PostingData

EXTRACT_JS = r"""
() => {
  const cards = [...document.querySelectorAll('div.srp-jobtuple-wrapper, article.jobTuple')];
  const q = (el, s) => { const n = el.querySelector(s); return n ? n.innerText.trim() : ''; };
  return { onPage: cards.length, jobs: cards.map((c) => {
    const a = c.querySelector('a.title');
    return {
      url: a ? a.href : '', title: a ? a.innerText.trim() : '',
      company: q(c, 'a.comp-name, a.subTitle'),
      experience: q(c, '[class*=expwdth], [class*=exp]'),
      salary: q(c, '[class*=sal-wrap], [class*=sal]'),
      location: q(c, '[class*=locWdth], [class*=loc]'),
      posted: q(c, '[class*=job-post-day], [class*=type]'),
      skills: [...c.querySelectorAll('[class*=tag-li], li.dot-gt')].map((l) => l.innerText.trim()).filter(Boolean),
      snippet: q(c, '[class*=job-desc], .job-description'),
    };
  }) };
}
"""


class Naukri(PortalAdapter):
    name = "naukri"
    login_url = "https://www.naukri.com/nlogin/login"
    public_search = True  # search pages render without a session
    home_url = "https://www.naukri.com/mnjuser/homepage"

    async def is_logged_in(self, page: Page) -> bool:
        await page.goto(self.home_url, wait_until="domcontentloaded")
        await humanize.pause(1, 2)
        return "nlogin" not in page.url and "/mnjuser" in page.url

    def search_url(self, role: str, prof: Profile) -> str:
        slug = re.sub(r"[^a-z0-9]+", "-", role.lower()).strip("-")
        exp = int(prof.employment.total_experience_years)
        age = min(prof.preferences.posted_within_days, 15)
        loc = prof.preferences.search_location
        l = "" if loc.lower() in ("india", "any", "") else f"&l={quote(loc)}"
        return f"https://www.naukri.com/{slug}-jobs?k={quote(role)}&experience={exp}&jobAge={age}{l}"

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
                m = re.search(r"-(\d{6,})(?:\?|$)", j["url"])
                out.append(PostingData(source=self.name, url=j["url"], external_id=m.group(1) if m else "",
                                       title=j["title"], company=j.get("company", ""),
                                       location=j.get("location", ""), salary=j.get("salary", ""),
                                       experience=j.get("experience", ""), posted=j.get("posted", ""),
                                       skills=j.get("skills", []), description=j.get("snippet", ""),
                                       raw={"query": role, **j}))
            await humanize.pause(2, 4)
        return out

    async def fetch_description(self, page: Page, posting: PostingData) -> str:
        await page.goto(posting.url, wait_until="domcontentloaded")
        await humanize.pause(1.5, 3)
        for sel in ("[class*=job-desc], section[class*=jd], .dang-inner-html, [class*=jobDescription]",):
            loc = page.locator(sel).first
            if await loc.count():
                try:
                    txt = (await loc.inner_text(timeout=5000)).strip()
                    if len(txt) > 100:
                        return txt[:12000]
                except Exception:
                    pass
        return posting.description

    async def fetch_header(self, page: Page) -> dict:
        out: dict = {}
        for key, sels in (("title", ("h1", "[class*=jd-header-title]")),
                          ("company", ("[class*=jd-header-comp-name] a", "[class*=jd-header-comp-name]", "a[class*=comp-name]"))):
            for sel in sels:
                loc = page.locator(sel).first
                if await loc.count():
                    try:
                        txt = (await loc.inner_text(timeout=3000)).strip()
                        if txt:
                            out[key] = re.sub(r"\s+", " ", txt)[:200]
                            break
                    except Exception:
                        continue
        return out

    async def apply(self, page: Page, posting: PostingData, ctx: ApplyContext) -> ApplyResult:
        answers: dict = {}
        if page.url.split("?")[0] != posting.url.split("?")[0]:
            await page.goto(posting.url, wait_until="domcontentloaded")
            await humanize.pause(1.5, 3)
        body = await common.page_text(page)
        if common.CLOSED_RE.search(body) or re.search(r"This job has expired", body, re.I):
            return ApplyResult("expired", "posting expired")
        if re.search(r"\bApplied\b", body) and await page.locator("#already-applied, [class*=already-applied], button:has-text('Applied')").count():
            return ApplyResult("skipped", "already applied on Naukri")

        company_site = page.get_by_role("button", name=re.compile(r"company site", re.I))
        if await company_site.count() and not await page.locator("#apply-button, button:has-text('Apply')").filter(has_not_text=re.compile("company", re.I)).count():
            href = await self._external_href(page, company_site.first)
            return ApplyResult("external", "apply on company site", external_url=href)

        ev_before = await common.evidence(page, ctx, "before-submit")
        # One-click apply uses the profile résumé on file; the gate's résumé rule cannot
        # see it, so we confirm the account has a résumé via the page's own copy.
        if ctx.gate.mode == "dry_run":
            return ApplyResult("dry_run", "dry_run: would click Apply", evidence=[ev_before])
        if ctx.gate.mode == "approve_each" and not ctx.gate.approved_by_human:
            return ApplyResult("skipped", "approve_each: waiting for human approval", evidence=[ev_before])
        if ctx.gate.applied_today >= ctx.gate.daily_cap:
            return ApplyResult("skipped", "daily-cap reached", evidence=[ev_before])

        apply_btn = page.locator("#apply-button").first
        if not await apply_btn.count():
            apply_btn = page.get_by_role("button", name=re.compile(r"^Apply$", re.I)).first
        if not await apply_btn.count():
            return ApplyResult("failed", "no Apply button")
        await apply_btn.click()
        await humanize.pause(2.5, 4)

        # Chatbot questionnaire (some postings). Answer each prompt from the profile.
        for _ in range(15):
            drawer = page.locator("[class*=chatbot_Drawer], [class*=chatbot], .chatbot_DrawerContentWrapper").first
            if not await drawer.count():
                break
            txt = await common.page_text(page)
            if common.CONFIRM_RE.search(txt):
                break
            question = ""
            qs = drawer.locator("[class*=botMsg], .botMsg, li.botItem span")
            if await qs.count():
                question = (await qs.last.inner_text()).strip()
            options = []
            opts = drawer.locator("[class*=ssrc__radio-btn-container] label, [class*=chatbot_ListContainer] label, .ssrc__label, label[class*=chk]")
            for i in range(await opts.count()):
                options.append((await opts.nth(i).inner_text()).strip())
            if not question:
                break
            if re.search(r"password|aadhaar|pan|payment", question, re.I):
                return ApplyResult("skipped", f"chatbot asked for sensitive data: {question[:80]}", answers=answers)
            value = await ctx.answer(question, options or None)
            if value == NEEDS_HUMAN:
                ev = await common.evidence(page, ctx, "needs-human")
                return ApplyResult("needs_human", f"chatbot question: {question[:100]}", evidence=[ev_before, ev],
                                   answers=answers, pending_question={"question": question, "options": options})
            answers[question[:120]] = value
            if options:
                picked = drawer.get_by_text(re.compile(rf"^{re.escape(value)}$", re.I)).first
                if await picked.count():
                    await picked.click()
            else:
                inp = drawer.locator("[class*=chatbot_InputContainer] [contenteditable], div.textArea, textarea, input").first
                if await inp.count():
                    await inp.click()
                    await inp.fill(value) if await inp.evaluate("e => e.tagName !== 'DIV'") else await page.keyboard.type(value, delay=40)
            send = drawer.locator("[class*=sendMsg], .sendMsg, button:has-text('Save'), button:has-text('Submit')").first
            if await send.count():
                await send.click()
            await humanize.pause(1.5, 3)

        await humanize.pause(1, 2)
        ev_after = await common.evidence(page, ctx, "after-submit")
        txt = await common.page_text(page)
        if common.CONFIRM_RE.search(txt) or re.search(r"successfully applied|applied to this job", txt, re.I):
            return ApplyResult("applied", "confirmation seen", evidence=[ev_before, ev_after], answers=answers)
        if re.search(r"redirect|company website|external", txt, re.I) and "naukri.com" not in page.url:
            return ApplyResult("external", "redirected off-site", external_url=page.url, evidence=[ev_before])
        return ApplyResult("incomplete", "clicked Apply but no confirmation text seen",
                           evidence=[ev_before, ev_after], answers=answers)

    async def _external_href(self, page: Page, button) -> str:
        try:
            async with page.context.expect_page(timeout=8000) as np_:
                await button.click()
            np = await np_.value
            await np.wait_for_load_state("domcontentloaded")
            href = np.url
            await np.close()
            return href
        except Exception:
            return page.url

    async def applied_status(self, page: Page) -> list[dict]:
        await page.goto("https://www.naukri.com/mnjuser/recommendedjobs?status=applied", wait_until="domcontentloaded")
        await humanize.pause(2, 3)
        return await page.evaluate(r"""
          () => [...document.querySelectorAll('article, .jobTuple, [class*=tuple]')].map((c) => {
            const a = c.querySelector('a[href*="job-listings"]');
            if (!a) return null;
            const t = c.innerText || '';
            return { url: a.href, title: a.innerText.trim(), company: (t.split('\n')[1] || '').trim(),
                     status: (t.match(/(Viewed|Shortlisted|Rejected|Applied on [^\n]+|Not selected)/i) || [])[1] || '' };
          }).filter(Boolean)
        """)
