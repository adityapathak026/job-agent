"""LinkedIn. Search URL params still work but redirect to the SDUI results page
(2026-12-12); the extractor reads that layout and falls back to the legacy one. The
Easy Apply opener was Confirmed 2026-07-27; the later steps are [Suspected] until the
first supervised run promotes them."""

from __future__ import annotations

import re
import time
from urllib.parse import quote

from playwright.async_api import Page

from app.browser import humanize
from app.config import settings
from app.core.identity import canon_url
from app.core.profile_schema import Profile
from app.portals import common
from app.portals.base import ApplyContext, ApplyResult, PortalAdapter, PostingData

EXTRACT_JS = r"""
() => {
  // 2026-12: LinkedIn redirects /jobs/search/ to the SDUI "AI-powered" results page. Cards
  // are div[role=button][componentkey="job-card-component-ref-<jobId>"]; class names are
  // fully hashed, so fields are read positionally from the card's <p> elements.
  const sdui = [...document.querySelectorAll('[role=button][componentkey^="job-card-component-ref-"]')];
  if (sdui.length) {
    const jobs = sdui.map((card) => {
      const id = (card.getAttribute('componentkey').match(/(\d+)$/) || [])[1] || '';
      const ps = [...card.querySelectorAll('p')].map((p) => {
        const vis = p.querySelector('span[aria-hidden="true"]');
        return (vis ? vis.innerText : p.innerText).trim();
      }).filter((t) => t && t !== '·');
      const txt = (card.innerText || '').replace(/\s+/g, ' ');
      return {
        id, title: ps[0] || '', company: ps[1] || '', location: ps[2] || '',
        easyApply: /Easy Apply/i.test(txt), promoted: /Promoted/i.test(txt),
        viewed: /\bViewed\b/.test(txt),
        posted: (txt.match(/(\d+\s+(?:minute|hour|day|week|month)s?\s+ago)/i) || [])[1] || '',
      };
    });
    return { onPage: sdui.length, hydrated: jobs.filter((j) => j.title).length, jobs, visible: document.visibilityState, layout: 'sdui' };
  }
  // Legacy layout (Confirmed 2026-07-27), kept as a fallback.
  const cards = [...document.querySelectorAll('li[data-occludable-job-id]')];
  const out = cards.map((li) => {
    const id = li.getAttribute('data-occludable-job-id');
    const t = li.querySelector('.job-card-list__title--link, a.job-card-container__link');
    const c = li.querySelector('.artdeco-entity-lockup__subtitle, .job-card-container__primary-description');
    const l = li.querySelector('.job-card-container__metadata-wrapper, .job-card-container__metadata-item');
    const txt = li.innerText || '';
    return { id, title: t ? t.innerText.trim().split('\n')[0] : '', company: c ? c.innerText.trim() : '',
             location: l ? l.innerText.trim().split('\n')[0] : '', easyApply: /Easy Apply/i.test(txt),
             promoted: /Promoted/i.test(txt), posted: (txt.match(/(\d+\s+(?:minute|hour|day|week|month)s?\s+ago)/i) || [])[1] || '' };
  });
  return { onPage: cards.length, hydrated: out.filter((o) => o.title).length, jobs: out, visible: document.visibilityState, layout: 'legacy' };
}
"""


class LinkedIn(PortalAdapter):
    name = "linkedin"
    login_url = "https://www.linkedin.com/login"
    home_url = "https://www.linkedin.com/feed/"

    async def is_logged_in(self, page: Page) -> bool:
        await page.goto(self.home_url, wait_until="domcontentloaded")
        await humanize.pause(1, 2)
        url = page.url
        if "/login" in url or "/authwall" in url or "/checkpoint" in url or "/uas/" in url:
            return False
        return await page.locator("[data-control-name='nav.settings'], .global-nav__me, img.global-nav__me-photo").count() > 0 \
            or "/feed" in url

    def search_url(self, role: str, prof: Profile) -> str:
        p = prof.preferences
        tpr = max(1, p.posted_within_days) * 86400
        exp = []
        if p.max_experience_filter_years <= 2:
            exp = ["2"]
        elif prof.employment.total_experience_years >= 8:
            exp = ["4", "5"]
        else:
            exp = ["3", "4"]
        remote = "&f_WT=2" if p.work_mode == ["Remote"] else ""
        return (f"https://www.linkedin.com/jobs/search/?keywords={quote(role)}"
                f"&location={quote(p.search_location)}&f_TPR=r{tpr}&f_E={'%2C'.join(exp)}"
                f"&f_AL=true&sortBy=DD{remote}")

    async def search(self, page: Page, profile: Profile, limit_per_role: int = 25) -> list[PostingData]:
        seen, out = set(), []
        for role in profile.preferences.target_roles:
            await page.goto(self.search_url(role, profile), wait_until="domcontentloaded")
            await humanize.pause(2, 4)
            if "/authwall" in page.url or "/login" in page.url:
                raise PermissionError("linkedin session expired")
            # Cards hydrate lazily (IntersectionObserver / SDUI lazy column) — scroll each into view.
            cards = page.locator("[role=button][componentkey^='job-card-component-ref-'], li[data-occludable-job-id]")
            n = min(await cards.count(), limit_per_role)
            for i in range(n):
                try:
                    await cards.nth(i).scroll_into_view_if_needed(timeout=3000)
                except Exception:
                    pass
                if i % 5 == 4:
                    await humanize.pause(0.3, 0.8)
            data = await page.evaluate(EXTRACT_JS)
            if not data.get("jobs"):
                await page.screenshot(path=str(settings.user_dir(0) / f"linkedin-empty-{int(time.time())}.png"))
            for j in data.get("jobs", [])[:limit_per_role]:
                if not j.get("id") or j["id"] in seen or not j.get("title"):
                    continue
                seen.add(j["id"])
                out.append(PostingData(
                    source=self.name, url=f"https://www.linkedin.com/jobs/view/{j['id']}/",
                    external_id=j["id"], title=j["title"], company=j.get("company", ""),
                    location=j.get("location", ""), posted=j.get("posted", ""),
                    easy_apply=bool(j.get("easyApply")), raw={"query": role, **j}))
            await humanize.pause(2, 5)
        return out

    async def fetch_description(self, page: Page, posting: PostingData) -> str:
        await page.goto(posting.url, wait_until="domcontentloaded")
        await humanize.pause(1.5, 3)
        if await common.click_text(page, r"^(see more|show more)", role="button"):
            pass
        for sel in ("#job-details", ".jobs-description__content", ".jobs-box__html-content",
                    "article.jobs-description__container"):
            loc = page.locator(sel).first
            if await loc.count():
                try:
                    txt = (await loc.inner_text(timeout=5000)).strip()
                    if len(txt) > 100:
                        return txt[:12000]
                except Exception:
                    continue
        return ""

    async def fetch_header(self, page: Page) -> dict:
        out: dict = {}
        for key, sels in (("title", ("h1", ".job-details-jobs-unified-top-card__job-title", ".top-card-layout__title")),
                          ("company", (".job-details-jobs-unified-top-card__company-name a", ".job-details-jobs-unified-top-card__company-name",
                                       "a.topcard__org-name-link", ".jobs-unified-top-card__company-name"))):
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
        if canon_url(page.url) != canon_url(posting.url):
            await page.goto(posting.url, wait_until="domcontentloaded")
            await humanize.pause(1.5, 3)
        body = await common.page_text(page)
        if common.CLOSED_RE.search(body):
            return ApplyResult("expired", "no longer accepting applications")
        if re.search(r"\bApplied\b\s+\d|You applied|Application submitted", body):
            return ApplyResult("skipped", "already applied on LinkedIn")

        # External apply: the button says "Apply" and opens the company site.
        easy = page.get_by_role("button", name=re.compile(r"^Easy Apply", re.I))
        if not await easy.count():
            ext = page.get_by_role("button", name=re.compile(r"^Apply$|Apply on company", re.I))
            if await ext.count():
                href = await self._external_href(page, ext.first)
                return ApplyResult("external", "off-site application", external_url=href)
            return ApplyResult("failed", "no apply control found")

        # Confirmed: only a real click opens the SDUI flow; navigating to the URL bounces.
        await easy.first.click()
        await humanize.pause(2, 3.5)
        modal = page.locator("div[role=dialog], .artdeco-modal").first
        if not await modal.count():
            return ApplyResult("failed", "Easy Apply modal did not open")

        for step in range(12):
            p = await common.probe(page)
            # SDUI stall: shell with 0% and no fields that never loads. Only navigating away clears it.
            if p.get("inModal") and p.get("progress") == 0 and not p.get("fields") and step >= 1:
                ev = await common.evidence(page, ctx, "sdui-stall")
                await page.goto("https://www.linkedin.com/jobs/", wait_until="domcontentloaded")
                return ApplyResult("skipped", "sdui-stall", evidence=[ev])
            if p.get("dangerHits"):
                blocks, _ = common.preflight.adjudicate(p, ctx.profile, ctx.gate)
                if any(b.startswith("payment-or-pii") for b in blocks):
                    await self._discard(page)
                    return ApplyResult("skipped", blocks[0], blocks=blocks)

            nh = await common.fill_from_probe(page, p, ctx, answers)
            if nh:
                nh.evidence.append(await common.evidence(page, ctx, "needs-human"))
                await self._discard(page)
                return nh

            buttons = p.get("buttons") or {}
            if buttons.get("submit"):
                ev_before = await common.evidence(page, ctx, "before-submit")
                p, blocks, warns = await common.run_gate(page, ctx, require_submit=True)
                if blocks:
                    await self._discard(page)
                    outcome = "dry_run" if any(b.startswith("dry_run") for b in blocks) else "skipped"
                    return ApplyResult(outcome, "; ".join(blocks)[:300], evidence=[ev_before],
                                       answers=answers, blocks=blocks, warns=warns)
                # Unfollow-company checkbox is noise; leave it. Submit.
                submit = page.get_by_role("button", name=re.compile(r"^Submit application$", re.I)).first
                await submit.click()
                await humanize.pause(2.5, 4)
                ev_after = await common.evidence(page, ctx, "after-submit")
                txt = await common.page_text(page)
                if re.search(r"application (was )?sent|Your application was sent|Done", txt, re.I):
                    await common.click_text(page, r"^(Done|Dismiss)$")
                    return ApplyResult("applied", "confirmation seen", evidence=[ev_before, ev_after],
                                       answers=answers, warns=warns)
                return ApplyResult("incomplete", "submitted but no confirmation text seen",
                                   evidence=[ev_before, ev_after], answers=answers, warns=warns)

            if buttons.get("review"):
                await common.click_text(page, r"^Review")
            elif buttons.get("next"):
                await common.click_text(page, r"^(Next|Continue)")
            else:
                ev = await common.evidence(page, ctx, "stuck")
                await self._discard(page)
                return ApplyResult("failed", "no Next/Review/Submit control on step", evidence=[ev])
            await humanize.pause(1.2, 2.5)
            # Validation errors keep us on the same step; a required field is unanswered.
            err = page.locator(".artdeco-inline-feedback--error, [role=alert]").first
            if await err.count():
                try:
                    msg = (await err.inner_text(timeout=2000)).strip()
                except Exception:
                    msg = "validation error"
                if msg and step >= 2 and p.get("requiredUnfilled"):
                    await self._discard(page)
                    return ApplyResult("needs_human", f"form validation: {msg[:120]}", answers=answers,
                                       pending_question={"question": (p["requiredUnfilled"][0].get("label") or msg)[:200],
                                                         "options": p["requiredUnfilled"][0].get("options") or []})
        await self._discard(page)
        return ApplyResult("failed", "exceeded 12 steps without reaching submit", answers=answers)

    async def _external_href(self, page: Page, button) -> str:
        try:
            async with page.context.expect_page(timeout=8000) as new_page:
                await button.click()
            np = await new_page.value
            await np.wait_for_load_state("domcontentloaded")
            href = np.url
            await np.close()
            return href
        except Exception:
            return page.url

    async def _discard(self, page: Page) -> None:
        """Close the modal and discard the draft so a half-filled application is not left
        dangling (LinkedIn raises a second 'Save this application?' dialog)."""
        try:
            await common.click_text(page, r"^Dismiss$")
            await humanize.pause(0.5, 1)
            dlg = page.get_by_text(re.compile(r"Save this application", re.I))
            if await dlg.count():
                await common.click_text(page, r"^Discard$")
        except Exception:
            pass

    async def applied_status(self, page: Page) -> list[dict]:
        await page.goto("https://www.linkedin.com/my-items/saved-jobs/?cardType=APPLIED",
                        wait_until="domcontentloaded")
        await humanize.pause(2, 3)
        rows = await page.evaluate(r"""
          () => [...document.querySelectorAll('li')].map((li) => {
            const a = li.querySelector('a[href*="/jobs/view/"]');
            if (!a) return null;
            const t = li.innerText || '';
            return { url: a.href, title: (a.innerText || '').trim().split('\n')[0],
                     company: (t.split('\n')[1] || '').trim(),
                     status: (t.match(/(Application viewed|Resume downloaded|Applied [^\n]+|No longer accepting)/i) || [])[1] || '' };
          }).filter(Boolean)
        """)
        return rows
