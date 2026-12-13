"""Apply on an ATS or company career page the agent has never seen.

Probe the DOM -> ask the strong tier to map every field to a profile fact -> fill ->
upload résumé -> re-probe -> submit gate -> submit -> look for a confirmation. Any
required field without a fact becomes a HumanTask. Workday is handed off: it demands
an account + password per company, which the gate forbids."""

from __future__ import annotations

import re

from playwright.async_api import Page

from app.browser import humanize
from app.core.answers import NEEDS_HUMAN, direct_lookup, map_form_fields, match_fact
from app.portals import common
from app.portals.ats.detect import detect
from app.portals.base import ApplyContext, ApplyResult

APPLY_LINK_RE = re.compile(r"^(apply( now| for this job| to this position)?|i'?m interested|start application)$", re.I)


async def _click_following_popups(page: Page, loc) -> Page:
    """Click; if the site opened the form in a new tab, continue there."""
    before = list(page.context.pages)
    await loc.first.click()
    await humanize.pause(2, 3.5)
    new = [p for p in page.context.pages if p not in before]
    if new:
        page = new[-1]
        try:
            await page.wait_for_load_state("domcontentloaded", timeout=15000)
        except Exception:
            pass
    return page


async def _open_application(page: Page, url: str) -> Page:
    """Land on the form. Company career pages often need two hops (posting -> Apply ->
    form, sometimes in a new tab); returns the page that holds the form."""
    await page.goto(url, wait_until="domcontentloaded")
    await humanize.pause(2, 3.5)
    # Greenhouse: the form is below the JD or behind "Apply"; Lever: /apply; Ashby: /application.
    if detect(url) == "lever" and not url.rstrip("/").endswith("/apply"):
        await page.goto(url.rstrip("/") + "/apply", wait_until="domcontentloaded")
        await humanize.pause(2, 3)
    elif detect(url) == "ashby" and "/application" not in url:
        await page.goto(url.rstrip("/") + "/application", wait_until="domcontentloaded")
        await humanize.pause(2, 3)
    else:
        for _hop in range(2):
            p = await common.probe(page)
            if len(p.get("fields", [])) >= 3:
                break
            clicked = False
            for loc in (page.get_by_role("link", name=APPLY_LINK_RE), page.get_by_role("button", name=APPLY_LINK_RE)):
                if await loc.count():
                    page = await _click_following_popups(page, loc)
                    clicked = True
                    break
            if not clicked:
                break
    return page


async def apply_generic(page: Page, url: str, ctx: ApplyContext, facts: list[tuple[str, str]]) -> ApplyResult:
    ats = detect(url)
    if ats in ("workday", "successfactors", "taleo", "icims"):
        return ApplyResult("needs_human", f"{ats} requires a per-company account/password — apply manually",
                           external_url=url, pending_question={"question": f"manual apply ({ats})", "options": [], "url": url})
    page = await _open_application(page, url)
    body = await common.page_text(page)
    if common.CLOSED_RE.search(body):
        return ApplyResult("expired", "posting closed")
    answers: dict = {}
    for step in range(6):
        p = await common.probe(page)
        if p.get("captcha"):
            ev = await common.evidence(page, ctx, "captcha")
            return ApplyResult("needs_human", "captcha on application form", evidence=[ev],
                               pending_question={"question": "captcha", "options": [], "url": page.url})
        if p.get("iframes") and len(p.get("fields", [])) < 2:
            return ApplyResult("needs_human", "form is inside an iframe the agent cannot fill", external_url=page.url,
                               pending_question={"question": "manual apply (iframe form)", "options": [], "url": page.url})
        if not p.get("fields") and not (p.get("buttons") or {}).get("submit"):
            ev = await common.evidence(page, ctx, "no-form")
            # The posting is real but the form is not reachable by the agent: hand the link over.
            return ApplyResult("needs_human", "no application form found on the company site — apply manually",
                               evidence=[ev], external_url=page.url,
                               pending_question={"question": "manual apply (company site)", "options": [], "url": page.url})

        shot = None
        if step == 0:
            try:
                shot = await page.screenshot(type="png")
            except Exception:
                shot = None
        # Cheap, exact answers first (name, e-mail, phone, notice, learned facts); the model only
        # maps what is left. A career page asking "First Name" must never become a human task.
        known: dict[int, str] = {}
        for f in p["fields"]:
            if f.get("filled") or not f.get("label"):
                continue
            v = match_fact(f["label"], facts) or direct_lookup(f["label"], ctx.profile)
            if v is not None and (not f.get("options") or v in f["options"]):
                known[f["idx"]] = v
        rest = [f for f in p["fields"] if f["idx"] not in known]
        mapping = {**(await map_form_fields(rest, ctx.profile, facts, screenshot=shot) if rest else {}), **known}
        by_idx = {f["idx"]: f for f in p["fields"]}
        for idx, value in mapping.items():
            f = by_idx.get(idx)
            if not f:
                continue
            if value == NEEDS_HUMAN:
                ev = await common.evidence(page, ctx, "needs-human")
                return ApplyResult("needs_human", f"no profile fact for: {f.get('label', '')[:80]}", evidence=[ev],
                                   answers=answers, external_url=page.url,
                                   pending_question={"question": f.get("label", ""), "options": f.get("options") or []})
            if value == "SKIP":
                continue
            if value == "RESUME":
                continue
            if f.get("tag") == "textarea" and re.search(r"why|cover|interested|motivat", f.get("label", ""), re.I) and len(value) < 40:
                value = await ctx.why_role() or value
            if await common.fill_field(page, f, value, ctx.resume_path):
                answers[f.get("label", "")[:120]] = value
        for f in p.get("fileInputs", []):
            if not f.get("fileCount") and re.search(r"resume|cv|curriculum|attach", (f.get("label") or f.get("name") or "resume"), re.I):
                try:
                    loc = page.locator(f"#{common._css_escape(f['id'])}") if f.get("id") else \
                        (page.locator(f"input[type=file][name=\"{common._esc(f['name'])}\"]") if f.get("name") else page.locator("input[type=file]").first)
                    await loc.set_input_files(ctx.resume_path)
                    await humanize.pause(1.5, 3)
                except Exception as e:
                    ctx.log(f"resume upload failed: {e}")

        p = await common.probe(page)
        if (p.get("buttons") or {}).get("submit"):
            ev_before = await common.evidence(page, ctx, "before-submit")
            p, blocks, warns = await common.run_gate(page, ctx, require_submit=True)
            if blocks:
                outcome = "dry_run" if any(b.startswith("dry_run") for b in blocks) else "skipped"
                return ApplyResult(outcome, "; ".join(blocks)[:300], evidence=[ev_before], answers=answers,
                                   blocks=blocks, warns=warns, external_url=page.url)
            await common.click_text(page, r"^(Submit( application)?|Apply( now)?|Send application|Complete application)$")
            await humanize.pause(3, 5)
            ev_after = await common.evidence(page, ctx, "after-submit")
            txt = await common.page_text(page)
            extra = re.compile(r"thank you|application received|we('ll| will) be in touch", re.I)
            if common.CONFIRM_RE.search(txt) or extra.search(txt):
                return ApplyResult("applied", "confirmation seen", evidence=[ev_before, ev_after], answers=answers, warns=warns,
                                   external_url=page.url, confirmation=common.confirmation_snippet(txt, extra))
            err = page.locator("[role=alert], .field_with_errors, .error, [class*=error]").first
            msg = ""
            if await err.count():
                try:
                    msg = (await err.inner_text(timeout=1500)).strip()[:120]
                except Exception:
                    pass
            return ApplyResult("incomplete", f"submitted but no confirmation seen {msg}".strip(),
                               evidence=[ev_before, ev_after], answers=answers, external_url=page.url)
        if not await common.click_text(page, r"^(Next|Continue|Save and continue)"):
            ev = await common.evidence(page, ctx, "stuck")
            return ApplyResult("failed", "no submit or next control", evidence=[ev], answers=answers, external_url=page.url)
        await humanize.pause(1.5, 3)
    return ApplyResult("failed", "exceeded 6 form steps", answers=answers, external_url=page.url)
