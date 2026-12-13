from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db.models import Application, Base, Posting, Resume, Run, User
from app.pipeline.housekeeping import prune_artifacts, reconsider_skipped

NOW = datetime(2026, 12, 13, tzinfo=timezone.utc)


def _db(tmp_path):
    eng = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(eng)
    db = Session(eng)
    u = User(email="a@example.com", password_hash="x")
    db.add(u); db.flush()
    def app(i, status, note, days_old, evidence=()):
        p = Posting(user_id=u.id, source="naukri", url=f"https://x/{i}", url_key=f"naukri:{i}", role_key=f"c{i}|t", company=f"C{i}", title="T")
        db.add(p); db.flush()
        files = []
        for e in evidence:
            f = tmp_path / e; f.write_bytes(b"png"); files.append(str(f))
        a = Application(user_id=u.id, posting_id=p.id, status=status, score=50, evidence=files,
                        history=[{"at": "2026-11-01T00:00:00+00:00", "status": status, "note": note}],
                        submission={"evidence": files} if files else {})
        db.add(a); db.flush()
        a.updated_at = NOW - timedelta(days=days_old)
        return a
    return db, u, app


def test_prune_removes_files_of_old_closed_applications_only(tmp_path):
    db, u, app = _db(tmp_path)
    old = app(1, "skipped", "rejected: score 40", 120, evidence=("a.png", "b.png"))
    fresh = app(2, "skipped", "rejected: score 40", 10, evidence=("c.png",))
    live = app(3, "applied", "ok", 200, evidence=("d.png",))
    pdf = tmp_path / "t.pdf"; pdf.write_bytes(b"pdf")
    db.add(Resume(user_id=u.id, filename="t.pdf", path=str(pdf), tailored_for=old.id))
    log = tmp_path / "run.log"; log.write_text("x")
    db.add(Run(user_id=u.id, status="done", started_at=NOW - timedelta(days=100), ended_at=NOW - timedelta(days=100), log_path=str(log)))
    db.flush()
    out = prune_artifacts(db, u.id, 90, now=NOW)
    assert out == {"applications": 1, "files": 2, "tailored": 1, "run_logs": 1}
    assert old.evidence == [] and not (tmp_path / "a.png").exists() and not pdf.exists() and not log.exists()
    assert (tmp_path / "c.png").exists() and (tmp_path / "d.png").exists() and fresh.evidence and live.evidence
    assert old.status == "skipped"  # rows are never deleted or changed in status
    assert prune_artifacts(db, u.id, 0) == {"skipped": "retention off"}


def test_reconsider_only_score_skips_older_than_the_window(tmp_path):
    db, u, app = _db(tmp_path)
    a = app(1, "skipped", "rejected: score 55 below threshold", 40)
    b = app(2, "skipped", "duplicate of #9 (Acme) via another source, 80% same text", 40)
    c = app(3, "skipped", "already applied on Naukri", 40)
    d = app(4, "skipped", "rejected: score 55", 5)
    e = app(5, "skipped", "declined by user", 40)
    again = reconsider_skipped(db, u.id, 30, now=NOW)
    assert [x.id for x in again] == [a.id]
    assert a.status == "discovered" and a.score is None and a.submission.get("reconsidered")
    assert b.status == c.status == d.status == e.status == "skipped"
    assert reconsider_skipped(db, u.id, 30, now=NOW) == []  # not twice
