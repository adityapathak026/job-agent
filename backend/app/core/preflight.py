"""Submit gate. Called immediately before every final submit click.

In `full_auto` nobody sees the form before it goes out, so the hard stops are enforced
by something that can actually stop the click. Ported from the job-hunt skill, which
added the `resume-unconfirmed` rule after a résumé-less application went to Flipkart
on 2026-07-27 and the agent reported success.

    blocks, warns = adjudicate(probe, profile, facts, ctx)
    if blocks: do not submit; log them.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from app.core.profile_schema import Profile

PROBE_JS = (Path(__file__).parent / "probe.js").read_text(encoding="utf-8")

# Danger terms that are a block regardless of context.
HARD_DANGER = {"aadhaar", "aadhar", "pan number", "pan card", "bank account", "ifsc",
               "password", "registration fee", "processing fee", "payment", "pay now",
               "credit card", "debit card", "upi", "cvv", "passport number",
               "social security", "ssn"}
# Terms that are only a warning (common on legitimate ATS forms; filled from profile).
SOFT_DANGER = {"date of birth"}


@dataclass
class GateContext:
    mode: str = "full_auto"            # full_auto | approve_each | dry_run
    require_submit: bool = True
    applied_today: int = 0
    daily_cap: int = 8
    is_duplicate: bool = False
    approved_by_human: bool = False    # approve_each: the human clicked Approve
    known_terms: set[str] = field(default_factory=set)


def known_answer_terms(prof: Profile, fact_patterns: list[str] | None = None) -> set[str]:
    """Substrings of questions the profile can legitimately answer."""
    terms = {
        "notice", "ctc", "salary", "compensation", "experience", "years", "relocat",
        "location", "city", "email", "phone", "mobile", "name", "gender", "resume", "cv",
        "linkedin", "portfolio", "github", "website", "current company", "employer",
        "degree", "education", "qualification", "university", "college", "remote",
        "laptop", "visa", "sponsor", "authoriz", "work permit", "notice period", "why",
        "cover letter", "about", "skills", "start", "join", "available", "country",
        "pronoun", "how did you hear", "referr", "address", "legally",
    }
    for s in prof.skills.core + prof.skills.secondary:
        terms.add(s.lower())
    for k in prof.screening_answers:
        terms.add(k.replace("_", " ").lower())
    for p in fact_patterns or []:
        terms.update(p.lower().split())
    return terms


def adjudicate(p: dict, prof: Profile, ctx: GateContext) -> tuple[list[str], list[str]]:
    """Return (blocks, warns). Non-empty blocks == DO NOT SUBMIT."""
    blocks, warns = [], []

    if ctx.mode == "dry_run":
        blocks.append("dry_run: submission mode is dry_run — never submit")
    if ctx.mode == "approve_each" and not ctx.approved_by_human:
        blocks.append("approve_each: waiting for human approval")
    if ctx.is_duplicate:
        blocks.append("duplicate: an application to this role already went out")
    if ctx.applied_today >= ctx.daily_cap:
        blocks.append(f"daily-cap: {ctx.applied_today}/{ctx.daily_cap} applications already today")

    # 1. Payment / PII. Never negotiable.
    hits = {h.lower() for h in (p.get("dangerHits") or [])}
    hard = sorted(hits & HARD_DANGER)
    if hard:
        blocks.append("payment-or-pii: form mentions " + ", ".join(hard[:6]) + " — abandon")
    soft = sorted(hits & SOFT_DANGER)
    if soft:
        warns.append("sensitive-field: " + ", ".join(soft))

    if p.get("captcha"):
        blocks.append("captcha: human verification present — hand off to the user")

    # 2. Résumé. The Flipkart rule.
    ev = p.get("resumeEvidence") or {}
    if ev.get("hasFileInput") or ev.get("selectedResumeCard") or ev.get("fileNameInText"):
        confirmed = ev.get("fileInputWithFile") or ev.get("selectedResumeCard") or ev.get("fileNameInText")
        if not confirmed:
            blocks.append("resume-unconfirmed: an upload field exists but no attached file, "
                          "selected résumé card, or filename is visible — NEVER submit résumé-less")
        elif not ev.get("fileInputWithFile") and not ev.get("selectedResumeCard"):
            warns.append(f"resume-weak-evidence: inferred only from page text "
                         f"({ev.get('fileNameInText')!r})")

    # 3. Unfilled required fields.
    unfilled = p.get("requiredUnfilled") or []
    if unfilled:
        labels = "; ".join((f.get("label") or f.get("name") or "?")[:60] for f in unfilled[:5])
        blocks.append(f"required-unfilled ({len(unfilled)}): {labels}")

    # 4. Unknown questions — a field we have no profile value for.
    known = ctx.known_terms or known_answer_terms(prof)
    for f in p.get("fields", []):
        lab = (f.get("label") or "").lower()
        if not lab or not f.get("required") or f.get("filled"):
            continue
        if not any(t in lab for t in known):
            warns.append(f"unknown-question: {lab[:80]!r} has no profile value")

    # 5. LinkedIn SDUI stall: modal shell that never loaded its step content.
    if p.get("inModal") and p.get("progress") == 0 and not p.get("fields"):
        blocks.append("sdui-stall: modal at 0% with no fields — navigate away, log skipped")

    # 6. Placeholder text left in a free-text answer.
    for f in p.get("fields", []):
        if f.get("tag") == "textarea" and 0 < f.get("valueLen", 0) < 15:
            warns.append(f"short-freetext: {(f.get('label') or '')[:50]!r} has only "
                         f"{f['valueLen']} chars — placeholder?")

    # 7. Forms inside iframes cannot be probed; treat as unverifiable.
    if p.get("iframes") and not p.get("fields") and not p.get("buttons", {}).get("submit"):
        blocks.append("iframe-form: application form is inside an iframe this probe cannot see")

    if ctx.require_submit and not (p.get("buttons") or {}).get("submit"):
        blocks.append("no-submit-button: final submit control not present — not on the last step")

    return blocks, warns
