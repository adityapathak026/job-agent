"""Résumé -> structured profile draft. The user confirms every field at onboarding;
nothing extracted here is treated as a fact until they do."""

from __future__ import annotations

import logging
from pathlib import Path

from app.llm import prompts, router

log = logging.getLogger(__name__)
MIN_CHARS = 200


def extract_text(path: str) -> str:
    p = Path(path)
    if p.suffix.lower() == ".pdf":
        import pdfplumber
        out = []
        with pdfplumber.open(str(p)) as pdf:
            for page in pdf.pages[:6]:
                out.append(page.extract_text() or "")
        return "\n".join(out).strip()
    if p.suffix.lower() in (".txt", ".md"):
        return p.read_text(encoding="utf-8", errors="ignore")
    if p.suffix.lower() == ".docx":
        try:
            import zipfile, re
            with zipfile.ZipFile(str(p)) as z:
                xml = z.read("word/document.xml").decode("utf-8", "ignore")
            return re.sub(r"<[^>]+>", " ", xml.replace("</w:p>", "\n"))
        except Exception:
            return ""
    return ""


async def parse_resume(text: str) -> dict | None:
    if len(text) < MIN_CHARS:
        return None
    try:
        res = await router.complete(prompts.load("resume_parse").format(text=text[:12000]), want_json=True,
                                    max_tokens=1500, temperature=0.0, deadline=150)
    except router.LLMUnavailable as e:
        log.warning("resume parse degraded: %s", e)
        return None
    return res.data if isinstance(res.data, dict) else None
