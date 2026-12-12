"""Screening questions -> grounded answers.

Order of resolution, cheapest and most reliable first:
 1. ProfileFact the user already confirmed for a similar question (keyword overlap).
 2. Direct profile lookup for the dozen recurring questions (notice, CTC, experience…).
 3. The model, grounded strictly in the profile; it must return NEEDS_HUMAN when no
    fact covers the question.
Anything unresolved becomes a HumanTask — the agent never guesses a fact."""

from __future__ import annotations

import json
import logging
import re

from app.core.profile_schema import Profile
from app.llm import prompts, router

log = logging.getLogger(__name__)
NEEDS_HUMAN = "NEEDS_HUMAN"
_STOP = {"what", "is", "your", "the", "a", "an", "of", "in", "to", "do", "you", "are", "have",
         "please", "enter", "how", "many", "much", "for", "this", "with", "and", "or", "be",
         "will", "can", "would", "current", "expected", "required", "select", "specify"}


def pattern_of(question: str) -> str:
    words = re.findall(r"[a-z0-9+#.]+", question.lower())
    return " ".join(sorted(set(w for w in words if w not in _STOP and len(w) > 1)))


def match_fact(question: str, facts: list[tuple[str, str]]) -> str | None:
    """facts: [(pattern, answer)]. Match when ≥70% of the fact's keywords occur."""
    q = set(pattern_of(question).split())
    best, best_score = None, 0.0
    for pattern, answer in facts:
        p = set(pattern.split())
        if not p:
            continue
        overlap = len(p & q) / len(p)
        if overlap >= 0.7 and overlap > best_score and len(p & q) >= 2 or p == q:
            best, best_score = answer, overlap
    return best


def _pick_option(value: str, options: list[str]) -> str | None:
    """Map a free value onto the closest option (Yes/No, numbers, substrings)."""
    v = value.strip().lower()
    for o in options:
        if o.strip().lower() == v:
            return o
    for o in options:
        if v and (v in o.lower() or o.lower() in v):
            return o
    if v in ("yes", "true"):
        return next((o for o in options if o.lower().startswith("y")), None)
    if v in ("no", "false"):
        return next((o for o in options if o.lower().startswith("n")), None)
    m = re.search(r"\d+(?:\.\d+)?", v)
    if m:
        n = float(m.group())
        for o in options:
            nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", o)]
            if len(nums) == 2 and nums[0] <= n <= nums[1] or len(nums) == 1 and nums[0] == n:
                return o
    return None


def direct_lookup(question: str, prof: Profile) -> str | None:
    q = question.lower()
    e, c, i = prof.employment, prof.compensation, prof.identity
    if re.search(r"notice period|notice", q):
        if "month" in q:
            return str(round(e.notice_period_days / 30))
        if "week" in q:
            return str(round(e.notice_period_days / 7))
        return str(e.notice_period_days)
    if re.search(r"(current|present).*(ctc|salary|compensation|package)", q) and c.current is not None:
        return str(c.current)
    if re.search(r"(expected|desired).*(ctc|salary|compensation|package)", q) and c.expected is not None:
        return str(c.expected)
    # Skill-specific years BEFORE total experience: "years of experience in React" must
    # answer with the React figure, never the overall one (a real mis-answer on 2026-12-12).
    for skill in prof.skills.core + prof.skills.secondary:
        sk = re.escape(skill.lower())
        if re.search(rf"years?.*\b{sk}\b|\b{sk}\b.*years?", q):
            key = f"years_{re.sub(r'[^a-z0-9]+', '', skill.lower())}"
            if key in prof.screening_answers:
                return prof.screening_answers[key]
            return None  # a skill we have no per-skill figure for: ask, don't substitute the total
    if re.search(r"(total|overall|years? of)\s+(work\s+)?experience", q) and \
            not re.search(r"experience\s+(do you have\s+|have you\s+)?(in|with|on|using)\s+\S", q):
        return str(int(e.total_experience_years)) if float(e.total_experience_years).is_integer() \
            else str(e.total_experience_years)
    if re.search(r"\bemail\b", q) and i.email:
        return i.email
    if re.search(r"phone|mobile|contact number", q) and i.phone:
        return i.phone
    if re.search(r"first name", q) and i.full_name:
        return i.full_name.split()[0]
    if re.search(r"last name|surname", q) and i.full_name:
        return i.full_name.split()[-1]
    if re.search(r"full name|^name$|your name", q) and i.full_name:
        return i.full_name
    if re.search(r"linkedin", q) and i.linkedin:
        return i.linkedin
    if re.search(r"portfolio|website", q) and i.portfolio:
        return i.portfolio
    if re.search(r"github", q) and i.github:
        return i.github
    if re.search(r"current (location|city)|where are you (based|located)", q) and i.location:
        return i.location
    if re.search(r"relocat", q):
        return "Yes" if prof.preferences.open_to_relocation else "No"
    if re.search(r"currently (employed|working)", q):
        return "Yes" if e.currently_employed else "No"
    if re.search(r"serving notice", q):
        return "Yes" if e.serving_notice else "No"
    if re.search(r"current (company|employer|organi[sz]ation)", q) and e.current_company:
        return e.current_company
    if re.search(r"(current|present) (title|designation|role)", q) and e.current_title:
        return e.current_title
    if re.search(r"highest (qualification|education|degree)", q) and prof.education.highest_qualification:
        return prof.education.highest_qualification
    if re.search(r"(sponsor|visa)", q) and "requires_visa_sponsorship" in prof.screening_answers:
        return prof.screening_answers["requires_visa_sponsorship"]
    if re.search(r"(authori[sz]ed|legally).*(work|employ)", q) and "authorized_to_work" in prof.screening_answers:
        return prof.screening_answers["authorized_to_work"]
    for key, val in prof.screening_answers.items():
        words = key.replace("_", " ").split()
        if len(words) >= 2 and all(w in q for w in words):
            return val
    return None


def _grounding(prof: Profile, facts: list[tuple[str, str]]) -> str:
    known = "\n".join(f"- {p}: {a}" for p, a in facts) or "(none yet)"
    return prompts.load("grounding").format(facts=json.dumps(prof.facts_blob(), indent=1),
                                            known_facts=known)


async def answer_question(question: str, prof: Profile, facts: list[tuple[str, str]],
                          options: list[str] | None = None) -> str:
    """Return the answer text, or NEEDS_HUMAN. Never raises for LLM trouble."""
    value = match_fact(question, facts) or direct_lookup(question, prof)
    if value is not None:
        if options:
            picked = _pick_option(value, options)
            return picked if picked else NEEDS_HUMAN
        return value
    opt_line = f"Options: {json.dumps(options)}" if options else ""
    try:
        res = await router.complete(prompts.load("question").format(q=question, options_line=opt_line),
                                    system=_grounding(prof, facts), want_json=True,
                                    max_tokens=300, temperature=0.0)
    except router.LLMUnavailable as e:
        log.warning("answer degraded for %r: %s", question, e)
        return NEEDS_HUMAN
    ans = (res.data or {}).get("answer", "") if isinstance(res.data, dict) else ""
    ans = str(ans).strip().strip('"')
    if not ans or NEEDS_HUMAN in ans.upper():
        return NEEDS_HUMAN
    if options:
        picked = _pick_option(ans, options)
        return picked if picked else NEEDS_HUMAN
    return ans


async def draft_why_role(prof: Profile, facts: list[tuple[str, str]], company: str, title: str,
                         description: str) -> str | None:
    jd = f"Company: {company}\nTitle: {title}\n{description}".strip()[:4000]
    try:
        res = await router.complete(prompts.load("why_role").format(jd=jd),
                                    system=_grounding(prof, facts), max_tokens=600, temperature=0.4)
    except router.LLMUnavailable:
        return None
    text = res.text.strip().strip('"')
    return text if len(text) > 40 else None


async def map_form_fields(fields: list[dict], prof: Profile, facts: list[tuple[str, str]],
                          screenshot: bytes | None = None) -> dict[int, str]:
    """ATS/generic forms: ask the strong tier to map every field to a value.
    Returns {idx: value} where value may be RESUME, SKIP or NEEDS_HUMAN."""
    compact = [{"idx": f["idx"], "label": f.get("label"), "type": f.get("type"),
                "required": f.get("required"), "options": f.get("options") or []}
               for f in fields if not f.get("filled")]
    if not compact:
        return {}
    try:
        res = await router.complete(prompts.load("form_map").format(fields=json.dumps(compact, indent=1)),
                                    system=_grounding(prof, facts), want_json=True, tier="strong",
                                    images=[screenshot] if screenshot else None,
                                    max_tokens=1500, temperature=0.0)
    except router.LLMUnavailable as e:
        log.warning("form mapping degraded: %s", e)
        return {f["idx"]: (NEEDS_HUMAN if f.get("required") else "SKIP") for f in compact}
    values = (res.data or {}).get("values", []) if isinstance(res.data, dict) else []
    out = {}
    for v in values:
        if isinstance(v, dict) and isinstance(v.get("idx"), int):
            out[v["idx"]] = str(v.get("value", "SKIP")).strip()
    # Anything the model did not mention is treated conservatively.
    for f in compact:
        out.setdefault(f["idx"], NEEDS_HUMAN if f.get("required") else "SKIP")
    # Hard rule: an option field must hold one of its options.
    by_idx = {f["idx"]: f for f in compact}
    for idx, val in list(out.items()):
        opts = by_idx[idx].get("options") or []
        if opts and val not in ("SKIP", "NEEDS_HUMAN", "RESUME"):
            picked = _pick_option(val, opts)
            out[idx] = picked if picked else (NEEDS_HUMAN if by_idx[idx].get("required") else "SKIP")
    return out
