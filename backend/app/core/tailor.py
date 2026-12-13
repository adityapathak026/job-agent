"""Per-posting résumé: the chosen base résumé re-emphasised for one job and rendered to
PDF. The model may reorder and reword; it may not invent. Every bullet it returns is
checked against the source text and dropped if it is not grounded there."""

from __future__ import annotations

import asyncio
import html
import logging
import re
from pathlib import Path

from app.core.profile_schema import Profile
from app.llm import prompts, router

log = logging.getLogger(__name__)
MIN_GROUNDING = 0.6


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9+#.]+", (text or "").lower()) if len(w) > 3}


def grounding(line: str, source: str) -> float:
    """Share of a line's meaningful words that occur in the source. 1.0 = fully grounded."""
    w = _words(line)
    if not w:
        return 1.0
    return len(w & _words(source)) / len(w)


def check(structured: dict, source: str) -> tuple[dict, list[str]]:
    """Drop anything the source does not support. Returns (clean, dropped_lines)."""
    dropped: list[str] = []
    out = {"headline": structured.get("headline", ""), "summary": structured.get("summary", ""),
           "experience": [], "skills": [], "education": [], "changes": list(structured.get("changes") or [])}
    for role in structured.get("experience") or []:
        if not isinstance(role, dict):
            continue
        bullets = []
        for b in role.get("bullets") or []:
            if grounding(str(b), source) >= MIN_GROUNDING:
                bullets.append(str(b))
            else:
                dropped.append(str(b))
        if grounding(f"{role.get('company', '')} {role.get('title', '')}", source) < 0.5:
            dropped.append(f"{role.get('company', '')} — {role.get('title', '')}")
            continue
        out["experience"].append({"company": role.get("company", ""), "title": role.get("title", ""),
                                  "period": role.get("period", ""), "bullets": bullets})
    src_words = _words(source)
    for s in structured.get("skills") or []:
        if any(w in src_words for w in _words(str(s))) or str(s).lower() in source.lower():
            out["skills"].append(str(s))
        else:
            dropped.append(f"skill: {s}")
    for e in structured.get("education") or []:
        if grounding(str(e), source) >= 0.5:
            out["education"].append(str(e))
        else:
            dropped.append(str(e))
    if grounding(out["summary"], source) < 0.5:
        out["summary"] = ""
    if dropped:
        out["changes"].append(f"{len(dropped)} line(s) the model added without support in the résumé were removed")
    return out, dropped


async def structure(prof: Profile, resume_text: str, company: str, title: str, description: str) -> dict | None:
    try:
        res = await router.complete(prompts.load("resume_tailor").format(company=company, title=title,
                                    description=(description or "")[:5000], resume=resume_text[:12000]),
                                    want_json=True, tier="strong", max_tokens=1800, temperature=0.2)
    except router.LLMUnavailable as e:
        log.warning("tailoring degraded: %s", e)
        return None
    if not isinstance(res.data, dict) or not res.data.get("experience"):
        return None
    clean, dropped = check(res.data, resume_text + "\n" + " ".join(prof.skills.core + prof.skills.secondary))
    clean["drafted_by"] = f"{res.provider}/{res.model}"
    clean["dropped"] = dropped
    return clean


def render_html(prof: Profile, t: dict) -> str:
    i = prof.identity
    e = lambda s: html.escape(str(s or ""))
    contact = " · ".join(x for x in (i.email, i.phone, i.location, i.linkedin or "", i.github or "", i.portfolio or "") if x)
    roles = "".join(
        f"<section class='role'><div class='rh'><b>{e(r['title'])}</b><span>{e(r['company'])}</span><em>{e(r['period'])}</em></div>"
        f"<ul>{''.join(f'<li>{e(b)}</li>' for b in r['bullets'])}</ul></section>" for r in t.get("experience", []))
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
    @page {{ size: A4; margin: 16mm 16mm 14mm; }}
    body {{ font: 10.5pt/1.4 -apple-system, "Segoe UI", Helvetica, Arial, sans-serif; color: #15171C; margin: 0; }}
    h1 {{ font-size: 20pt; margin: 0 0 2px; letter-spacing: -0.01em; }}
    .hl {{ font-size: 11.5pt; color: #0E7C66; font-weight: 600; margin: 0 0 4px; }}
    .contact {{ color: #4B5059; font-size: 9.5pt; margin-bottom: 10px; }}
    h2 {{ font-size: 9.5pt; text-transform: uppercase; letter-spacing: .08em; color: #7C818B; border-bottom: 1px solid #E7E4DD; padding-bottom: 2px; margin: 12px 0 6px; }}
    p {{ margin: 0 0 6px; }}
    .role {{ margin-bottom: 7px; }} .rh {{ display: flex; gap: 8px; align-items: baseline; }}
    .rh span {{ color: #4B5059; }} .rh em {{ margin-left: auto; color: #7C818B; font-style: normal; font-size: 9.5pt; }}
    ul {{ margin: 3px 0 0 16px; padding: 0; }} li {{ margin: 0 0 2px; }}
    .skills {{ display: flex; flex-wrap: wrap; gap: 4px 6px; }} .skills span {{ border: 1px solid #E7E4DD; border-radius: 4px; padding: 1px 6px; font-size: 9.5pt; }}
    </style></head><body>
    <h1>{e(i.full_name)}</h1><div class="hl">{e(t.get('headline'))}</div><div class="contact">{e(contact)}</div>
    {f"<h2>Summary</h2><p>{e(t.get('summary'))}</p>" if t.get('summary') else ''}
    <h2>Experience</h2>{roles}
    {f"<h2>Skills</h2><div class='skills'>{''.join(f'<span>{e(s)}</span>' for s in t.get('skills', []))}</div>" if t.get('skills') else ''}
    {f"<h2>Education</h2>{''.join(f'<p>{e(x)}</p>' for x in t.get('education', []))}" if t.get('education') else ''}
    </body></html>"""


async def to_pdf(html_doc: str, out: Path) -> Path:
    """Render with Playwright's bundled Chromium (no profile, so it never touches the agent's browser)."""
    from playwright.async_api import async_playwright
    out.parent.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        try:
            page = await browser.new_page()
            await page.set_content(html_doc, wait_until="load")
            await page.pdf(path=str(out), format="A4", print_background=True, prefer_css_page_size=True)
        finally:
            await browser.close()
    return out


async def tailor_to_file(prof: Profile, resume_text: str, company: str, title: str, description: str, out: Path) -> dict | None:
    t = await structure(prof, resume_text, company, title, description)
    if not t or not t["experience"]:
        return None
    await asyncio.wait_for(to_pdf(render_html(prof, t), out), timeout=90)
    return t
