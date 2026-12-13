"""Retention. Database rows are permanent: the duplicate check and the insights panel
depend on history. Files are not: screenshots, tailored PDFs and run logs of closed
applications are deleted after `artifact_retention_days`. Separately, postings skipped on
score can be put back for re-scoring after `reconsider_skipped_days` (profile and
threshold change; a posting from last month may now fit)."""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Application, Resume, Run

CLOSED = ("skipped", "expired", "rejected")
RECONSIDERABLE = re.compile(r"^rejected: ")           # score / filter rejections only
NEVER_RECONSIDER = re.compile(r"duplicate|already applied|declined by user|agency", re.I)


def _aware(d: datetime | None) -> datetime | None:
    return d.replace(tzinfo=timezone.utc) if d and d.tzinfo is None else d


def _unlink(path: str) -> bool:
    try:
        Path(path).unlink()
        return True
    except FileNotFoundError:
        return False
    except OSError:
        return False


def prune_artifacts(db: Session, user_id: int, days: int, now: datetime | None = None) -> dict:
    """Delete files (never rows) belonging to closed applications and old runs."""
    if days <= 0:
        return {"skipped": "retention off"}
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=days)
    out = {"applications": 0, "files": 0, "tailored": 0, "run_logs": 0}
    apps = db.scalars(select(Application).where(Application.user_id == user_id, Application.status.in_(CLOSED))).all()
    # Decide eligibility before touching anything: editing a row bumps updated_at.
    eligible = {a.id for a in apps if (_aware(a.updated_at) or now) <= cutoff}
    for r in db.scalars(select(Resume).where(Resume.user_id == user_id, Resume.tailored_for.is_not(None))).all():
        if r.tailored_for in eligible:
            _unlink(r.path)
            db.delete(r)
            out["tailored"] += 1
    for a in apps:
        if a.id not in eligible or not (a.evidence or (a.submission or {}).get("evidence")):
            continue
        removed = sum(_unlink(p) for p in (a.evidence or []))
        a.evidence = []
        if a.submission and a.submission.get("evidence"):
            a.submission = {**a.submission, "evidence": [], "artifacts_pruned": now.isoformat(timespec="seconds")}
        out["applications"] += 1
        out["files"] += removed
    for run in db.scalars(select(Run).where(Run.user_id == user_id)).all():
        if run.log_path and (_aware(run.ended_at or run.started_at) or now) <= cutoff and _unlink(run.log_path):
            run.log_path = ""
            out["run_logs"] += 1
    return out


def reconsider_skipped(db: Session, user_id: int, days: int, now: datetime | None = None, cap: int = 25) -> list[Application]:
    """Put score-skipped postings back to `discovered` so the next scoring pass sees them."""
    if days <= 0:
        return []
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=days)
    out: list[Application] = []
    for a in db.scalars(select(Application).where(Application.user_id == user_id, Application.status == "skipped")
                        .order_by(Application.updated_at)).all():
        if (_aware(a.updated_at) or now) > cutoff:
            continue
        last = (a.history or [{}])[-1].get("note", "")
        if not RECONSIDERABLE.match(last) or NEVER_RECONSIDER.search(last) or (a.submission or {}).get("reconsidered"):
            continue
        a.score, a.why, a.breakdown = None, "", {}
        a.submission = {**(a.submission or {}), "reconsidered": now.isoformat(timespec="seconds")}
        a.move("discovered", f"reconsidered after {days} days; will be re-scored", force=True)
        out.append(a)
        if len(out) >= cap:
            break
    return out
