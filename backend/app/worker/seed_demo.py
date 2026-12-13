"""Seed a demo account with plausible, clearly-labelled data so a fresh install (or a
hosted demo) shows the dashboard in motion. Everything is marked DEMO and the account
runs in dry_run mode, so nothing can ever be submitted from it."""

from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.api.deps import hash_password
from app.core.identity import role_key
from app.core.profile_schema import Profile
from app.db.models import Application, HumanTask, OutboundEmail, Posting, Profile as ProfileRow, Run, User

COMPANIES = ["Northwind Labs", "Acme Fintech", "Orbit Trading", "Kestrel Health", "Lumen Retail", "Halide Systems", "Verdant AI", "Pavo Logistics"]
TITLES = ["Frontend Engineer", "Senior Frontend Developer", "React Developer", "Full Stack Engineer (React/Node)", "UI Engineer", "Lead Frontend Engineer"]
SOURCES = ["linkedin", "naukri", "shine", "indeed", "greenhouse"]
JD = ("DEMO POSTING. We are hiring a {title} to build real-time React and TypeScript interfaces for {company}. You will own "
      "component architecture, performance and accessibility, work with WebSocket feeds, Redux Toolkit and RTK Query, "
      "and collaborate with product and backend teams. 3-7 years of experience. Hybrid.")


def seed(db, email: str = "demo@example.com", password: str = "demo-demo-1", days: int = 21, seed_value: int = 7) -> int:
    rnd = random.Random(seed_value)
    if db.scalar(select(User).where(User.email == email)):
        raise SystemExit(f"{email} already exists; delete it first or pick another e-mail")
    u = User(email=email, password_hash=hash_password(password), name="Demo User")
    db.add(u); db.flush()
    prof = Profile.model_validate({
        "identity": {"full_name": "Demo User", "email": email, "phone": "9000000000", "location": "Mumbai"},
        "employment": {"current_company": "Example Corp", "current_title": "Frontend Engineer", "total_experience_years": 4, "notice_period_days": 30},
        "compensation": {"current": 18, "expected": 26}, "skills": {"core": ["React", "TypeScript", "Redux Toolkit"], "secondary": ["Node", "Next.js"]},
        "preferences": {"target_roles": ["Frontend Engineer", "React Developer"]},
        "pitch": {"headline": "Frontend engineer for fast, real-time interfaces", "highlights": ["Rebuilt a trading UI used by 100K users"]},
        "submission": {"mode": "dry_run"}, "accepted_automation_risk": True})
    db.add(ProfileRow(user_id=u.id, data=prof.model_dump()))
    now = datetime.now(timezone.utc)
    n = 0
    for day in range(days, 0, -1):
        day_at = now - timedelta(days=day, hours=rnd.randint(0, 6))
        run = Run(user_id=u.id, trigger="schedule", status="done", started_at=day_at, ended_at=day_at + timedelta(minutes=rnd.randint(4, 18)),
                  counts={"scanned": {"linkedin": rnd.randint(20, 40), "naukri": rnd.randint(10, 30)}, "new": 0, "applied": 0, "shortlisted": 0},
                  report="DEMO run")
        db.add(run)
        for _ in range(rnd.randint(4, 9)):
            company, title, source = rnd.choice(COMPANIES), rnd.choice(TITLES), rnd.choice(SOURCES)
            ext = str(rnd.randint(10 ** 9, 10 ** 10))
            url = {"linkedin": f"https://www.linkedin.com/jobs/view/{ext}/", "naukri": f"https://www.naukri.com/job-listings-demo-{ext}",
                   "shine": f"https://www.shine.com/jobs/demo/{ext}", "indeed": f"https://www.indeed.com/viewjob?jk={ext[:16]}",
                   "greenhouse": f"https://boards.greenhouse.io/demo/jobs/{ext}"}[source]
            p = Posting(user_id=u.id, source=source, external_id=ext, url=url, url_key=f"{source}:{ext}", role_key=role_key(company, title) + f"|{ext[-3:]}",
                        company=company, title=title, location=rnd.choice(["Mumbai (Hybrid)", "Bengaluru (Remote)", "Pune", "Remote"]),
                        salary=rnd.choice(["", "20-30 LPA", "25-40 LPA"]), experience=rnd.choice(["3-6 Yrs", "4-8 Yrs"]),
                        description=JD.format(title=title, company=company), discovered_at=day_at, easy_apply=source == "linkedin")
            db.add(p); db.flush()
            score = rnd.choice([34, 48, 55, 62, 68, 74, 81, 88])
            a = Application(user_id=u.id, posting_id=p.id, score=score, why="DEMO: scored against the demo profile",
                            breakdown={"core_stack": score // 4, "seniority": 15, "compensation": 12, "role_primary": 14, "notice_compat": 10, "company_quality": 8},
                            history=[{"at": day_at.isoformat(timespec="seconds"), "status": "discovered", "note": source}])
            db.add(a); db.flush()
            run.counts = {**run.counts, "new": run.counts["new"] + 1}
            if score < 60:
                a.status = "skipped"; a.history = [*a.history, {"at": (day_at + timedelta(minutes=2)).isoformat(timespec="seconds"), "status": "skipped", "note": f"rejected: score {score}"}]
                continue
            run.counts = {**run.counts, "shortlisted": run.counts["shortlisted"] + 1}
            a.history = [*a.history, {"at": (day_at + timedelta(minutes=2)).isoformat(timespec="seconds"), "status": "shortlisted", "note": f"score {score} via demo"}]
            if rnd.random() < 0.7:
                run.counts = {**run.counts, "applied": run.counts["applied"] + 1}
                at = day_at + timedelta(minutes=rnd.randint(5, 30))
                a.status, a.applied_at = "applied", at
                a.history = [*a.history, {"at": at.isoformat(timespec="seconds"), "status": "applied", "note": "DEMO: form submitted"}]
                a.submission = {"channel": source, "url": url, "at": at.isoformat(timespec="seconds"), "mode": "dry_run", "outcome": "applied",
                                "verdict": "confirmed", "confirmation": "Your application was sent (demo)", "resume": "demo-resume.pdf", "answers": {"Notice period (days)": "30"}}
                r = rnd.random()
                if day > 3 and r < 0.18:
                    later = at + timedelta(days=rnd.randint(2, 6))
                    a.status = "screening"; a.history = [*a.history, {"at": later.isoformat(timespec="seconds"), "status": "screening", "note": "mail: recruiter screen (demo)"}]
                    if r < 0.08:
                        later2 = later + timedelta(days=rnd.randint(2, 5))
                        a.status = "interviewing"; a.history = [*a.history, {"at": later2.isoformat(timespec="seconds"), "status": "interviewing", "note": "mail: technical round (demo)"}]
                        a.submission = {**a.submission, "interview": {"start": (now + timedelta(days=rnd.randint(1, 6), hours=10)).isoformat(), "location": "video", "meeting_link": "https://meet.example.com/demo"}}
                elif day > 5 and r < 0.33:
                    later = at + timedelta(days=rnd.randint(3, 9))
                    a.status = "rejected"; a.history = [*a.history, {"at": later.isoformat(timespec="seconds"), "status": "rejected", "note": "mail: not moving forward (demo)"}]
            else:
                a.status = "shortlisted"
            n += 1
    # one pending approval and one recruiter e-mail, so Needs you and the outbound log are not empty
    pending = db.scalars(select(Application).where(Application.user_id == u.id, Application.status == "shortlisted")).first()
    if pending:
        pending.status = "needs_human"
        db.add(HumanTask(user_id=u.id, kind="review", title=f"Approve application: {pending.posting.company} — {pending.posting.title}",
                         payload={"answers": {"Notice period (days)": "30", "Expected CTC (LPA)": "26"}, "url": pending.posting.url}, application_id=pending.id))
    sent = db.scalars(select(Application).where(Application.user_id == u.id, Application.status == "applied")).first()
    if sent:
        db.add(OutboundEmail(user_id=u.id, application_id=sent.id, to_addr="talent@example.com", subject=f"{sent.posting.title} — Demo User",
                             body="DEMO e-mail body. Résumé attached.", status="sent", kind="application", sent_at=sent.applied_at))
    db.commit()
    return n
