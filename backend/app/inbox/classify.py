from __future__ import annotations

import logging
import re

from sqlalchemy.orm import Session

from app.db.models import Application, EmailEvent
from app.llm import prompts, router

log = logging.getLogger(__name__)
BUCKETS = ("rejection", "interview", "screening", "offer", "acknowledgement", "alert", "unrelated")
# Cheap deterministic pass before the model.
RULES = (("rejection", r"regret|not (be )?moving forward|other candidates|unfortunately|not selected|decided not to"),
         ("interview", r"\binterview\b|schedule a (call|conversation)|availability|technical round|meet the team"),
         ("offer", r"offer letter|pleased to offer|job offer"),
         ("screening", r"shortlisted|assessment|hackerrank|codility|coding (test|challenge)|quick chat|screening call"),
         ("acknowledgement", r"received your application|thank you for applying|application (has been )?received|"
                             r"we have received|application submitted"))


def _rule_bucket(subject: str, body: str) -> str | None:
    text = f"{subject}\n{body[:1500]}"
    for bucket, pat in RULES:
        if re.search(pat, text, re.I):
            return bucket
    return None


async def classify_and_store(db: Session, user_id: int, m: dict, apps: list[Application]) -> EmailEvent | None:
    ev = EmailEvent(user_id=user_id, message_id=m["id"], received_at=m.get("received_at"),
                    sender=m.get("sender", "")[:500], subject=m.get("subject", "")[:500])
    if m.get("alert"):
        ev.bucket, ev.confidence = "alert", 1.0
        db.add(ev)
        return ev
    rule = _rule_bucket(ev.subject, m.get("body", ""))
    listing = "\n".join(f"{a.id} | {a.posting.company} | {a.posting.title}" for a in apps[:60])
    try:
        res = await router.complete(
            prompts.load("mail_classify").format(applications=listing, sender=ev.sender, subject=ev.subject,
                                                 body=(m.get("body") or "")[:2500]),
            want_json=True, max_tokens=300, temperature=0.0)
        d = res.data if isinstance(res.data, dict) else {}
    except router.LLMUnavailable as e:
        log.warning("mail classify degraded: %s", e)
        d = {}
    bucket = d.get("bucket") if d.get("bucket") in BUCKETS else (rule or "unrelated")
    if rule and bucket in ("unrelated", "acknowledgement") and rule not in ("acknowledgement",):
        bucket = rule  # a strong keyword beats a hesitant model
    ev.bucket = bucket
    try:
        ev.confidence = float(d.get("confidence") or (0.6 if rule else 0.3))
    except (TypeError, ValueError):
        ev.confidence = 0.3
    aid = d.get("application_id")
    ev.application_id = aid if isinstance(aid, int) and any(a.id == aid for a in apps) and ev.confidence >= 0.6 else None
    ev.needs_reply = (bool(d.get("needs_reply")) or bucket in ("interview", "offer")) and \
        bucket not in ("alert", "acknowledgement", "unrelated")
    ev.summary = str(d.get("summary") or "")[:300]
    db.add(ev)
    return ev
