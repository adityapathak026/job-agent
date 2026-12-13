"""Shared mechanics for every apply flow: probing the form, filling a field by its
probe record, running the submit gate, and recognising a confirmation."""

from __future__ import annotations

import re

from playwright.async_api import Locator, Page, TimeoutError as PWTimeout

from app.browser import humanize
from app.core import preflight
from app.core.answers import NEEDS_HUMAN
from app.portals.base import ApplyContext, ApplyResult

CONFIRM_RE = re.compile(
    r"applied to [\"“']|application (was )?(sent|submitted|received)|thank you for (applying|your application)|"
    r"successfully applied|you('ve| have) applied|we('ve| have) received your application|"
    r"your application has been (sent|submitted|received)|applied successfully", re.I)
CLOSED_RE = re.compile(r"no longer accepting applications|this job is (closed|no longer available)|"
                       r"job (has )?expired|position has been filled", re.I)


async def probe(page: Page) -> dict:
    return await page.evaluate(preflight.PROBE_JS)


def _esc(s: str) -> str:
    return re.sub(r'(["\\])', r"\\\1", s)


def locator_for(page: Page, f: dict) -> Locator:
    if f.get("id"):
        return page.locator(f"#{_css_escape(f['id'])}").first
    if f.get("name"):
        return page.locator(f"{f.get('tag', '')}[name=\"{_esc(f['name'])}\"]").first
    if f.get("label"):
        return page.get_by_label(f["label"][:60], exact=False).first
    return page.locator(f"{f.get('tag') or 'input'}").nth(f.get("idx", 0))


def _css_escape(s: str) -> str:
    return re.sub(r"([^a-zA-Z0-9_-])", lambda m: "\\" + m.group(1), s)


async def fill_field(page: Page, f: dict, value: str, resume_path: str = "") -> bool:
    """Fill one probed field. Returns False when it could not be done."""
    t, tag = f.get("type", ""), f.get("tag", "")
    try:
        if t == "file" or (tag == "input" and f.get("accept")):
            if value == "RESUME" and resume_path:
                await locator_for(page, f).set_input_files(resume_path)
                await humanize.pause(1, 2)
                return True
            return False
        if t in ("radio", "checkbox"):
            name = f.get("name")
            group = page.locator(f"input[name=\"{_esc(name)}\"]") if name else page.locator(f"input[type={t}]")
            n = await group.count()
            for i in range(n):
                opt = group.nth(i)
                lab = await _label_text(page, opt)
                if lab and (lab.strip().lower() == value.strip().lower() or value.lower() in lab.lower()):
                    await _click_choice(page, opt)
                    return True
            if t == "checkbox" and n == 1 and value.lower() in ("yes", "true", "on", "agree"):
                await _click_choice(page, group.first)
                return True
            return False
        loc = locator_for(page, f)
        if tag == "select":
            try:
                await loc.select_option(label=value)
            except Exception:
                await loc.select_option(value=value)
            await humanize.pause(0.2, 0.5)
            return True
        if t == "combobox" or (await loc.get_attribute("role")) == "combobox":
            await loc.click()
            await loc.fill(value[:80])
            await humanize.pause(0.6, 1.2)
            opt = page.get_by_role("option", name=re.compile(re.escape(value[:40]), re.I)).first
            if await opt.count():
                await opt.click()
            else:
                await loc.press("Enter")
            return True
        await humanize.type_text(loc, value)
        return True
    except PWTimeout:
        return False
    except Exception:
        return False


async def _label_text(page: Page, opt: Locator) -> str:
    oid = await opt.get_attribute("id")
    if oid:
        lab = page.locator(f"label[for=\"{_esc(oid)}\"]").first
        if await lab.count():
            return (await lab.inner_text()).strip()
    parent = opt.locator("xpath=ancestor::label[1]")
    if await parent.count():
        return (await parent.inner_text()).strip()
    aria = await opt.get_attribute("aria-label")
    return aria or (await opt.get_attribute("value")) or ""


async def _click_choice(page: Page, opt: Locator) -> None:
    oid = await opt.get_attribute("id")
    lab = page.locator(f"label[for=\"{_esc(oid)}\"]").first if oid else None
    if lab is not None and await lab.count():
        await lab.click()
    else:
        await opt.check(force=True)
    await humanize.pause(0.2, 0.5)


async def fill_from_probe(page: Page, p: dict, ctx: ApplyContext, answers: dict,
                          why_role_label=re.compile(r"why|cover letter|interested|motivat|about you", re.I)
                          ) -> ApplyResult | None:
    """Fill every unfilled field on the current step using the answer function.
    Returns an ApplyResult(needs_human) if a REQUIRED question cannot be answered."""
    for f in p.get("fields", []):
        if f.get("filled") or not f.get("label"):
            continue
        label = f["label"]
        options = f.get("options") or None
        if f.get("tag") == "textarea" and why_role_label.search(label):
            value = await ctx.why_role() or NEEDS_HUMAN
        else:
            value = await ctx.answer(label, options)
        if value == NEEDS_HUMAN:
            if f.get("required"):
                return ApplyResult("needs_human", reason=f"no profile fact for: {label[:80]}",
                                   answers=answers, pending_question={"question": label,
                                                                      "options": options or []})
            continue
        ok = await fill_field(page, f, value, ctx.resume_path)
        if ok:
            answers[label[:120]] = value
        elif f.get("required"):
            ctx.log(f"could not fill required field {label!r}")
    for f in p.get("fileInputs", []):
        if not f.get("fileCount") and f.get("visible") and re.search(r"resume|cv|curriculum", (f.get("label") or f.get("name") or "resume"), re.I):
            await fill_field(page, {**f, "type": "file", "tag": "input"}, "RESUME", ctx.resume_path)
    return None


async def run_gate(page: Page, ctx: ApplyContext, require_submit: bool = True) -> tuple[dict, list[str], list[str]]:
    p = await probe(page)
    ctx.gate.require_submit = require_submit
    blocks, warns = preflight.adjudicate(p, ctx.profile, ctx.gate)
    return p, blocks, warns


async def page_text(page: Page) -> str:
    try:
        return (await page.locator("body").inner_text(timeout=5000))[:20000]
    except Exception:
        return ""


def confirmation_snippet(text: str, extra: re.Pattern | None = None) -> str:
    """The sentence that matched CONFIRM_RE (or `extra`), for the submission summary."""
    m = CONFIRM_RE.search(text) or (extra.search(text) if extra else None)
    if not m:
        return ""
    start = max(0, text.rfind(".", 0, m.start()) + 1, m.start() - 120)
    end = text.find(".", m.end())
    end = m.end() + 160 if end == -1 else min(end + 1, m.end() + 160)
    return re.sub(r"\s+", " ", text[start:end]).strip()[:240]


async def looks_confirmed(page: Page) -> bool:
    return bool(CONFIRM_RE.search(await page_text(page)))


async def looks_closed(page: Page) -> bool:
    return bool(CLOSED_RE.search(await page_text(page)))


async def click_text(page: Page, pattern: str | re.Pattern, role: str = "button") -> bool:
    """Click a control by its visible text. Hashed class names rotate per deploy on
    LinkedIn and Naukri; text does not."""
    pat = re.compile(pattern, re.I) if isinstance(pattern, str) else pattern
    for loc in (page.get_by_role(role, name=pat), page.get_by_text(pat, exact=False)):
        try:
            if await loc.count():
                await loc.first.click(timeout=8000)
                await humanize.pause()
                return True
        except Exception:
            continue
    return False


async def evidence(page: Page, ctx: ApplyContext, stage: str) -> str:
    path = ctx.evidence_dir / f"{ctx.tag}-{stage}.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        await page.screenshot(path=str(path))
        return str(path)
    except Exception:
        return ""
