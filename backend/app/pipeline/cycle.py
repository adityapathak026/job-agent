"""One full cycle for one user: preconditions -> discover -> dedupe -> score ->
tailor+apply (gated) -> log -> track -> report. Resumable in the sense that every
step persists before the next begins, so a crash mid-run loses at most one posting."""

from __future__ import annotations

import asyncio
import logging
import traceback
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.browser import humanize
from app.browser.session import BrowserSession
from app.config import settings
from app.core import answers as answers_mod
from app.core.contacts import extract_emails
from app.core.identity import canon_url, role_key
from app.core.preflight import GateContext, known_answer_terms
from app.core.profile_schema import Profile
from app.core.scoring import score_postings
from app.db.models import (REAPPLYABLE, Application, GlobalFlag, HumanTask, OAuthToken, OutboundEmail, PortalSession, Posting,
                           ProfileFact, Resume, Run, User, utcnow)
from app.db.session import SessionLocal
from app.inbox import alerts, outbound
from app.pipeline import followup, track
from app.portals.ats import boards
from app.portals.ats.generic_form import apply_generic
from app.portals.base import ApplyContext, ApplyResult, PostingData
from app.portals.registry import adapters_for

log = logging.getLogger(__name__)


class RunLogger:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        self.lines: list[str] = []

    def __call__(self, msg: str) -> None:
        line = f"{datetime.now().strftime('%H:%M:%S')} {msg}"
        self.lines.append(line)
        log.info("[run] %s", msg)
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")


def _facts(db: Session, user_id: int) -> list[tuple[str, str]]:
    rows = db.scalars(select(ProfileFact).where(ProfileFact.user_id == user_id)).all()
    return [(r.pattern, r.answer) for r in rows]


def _applied_today(db: Session, user_id: int) -> int:
    since = datetime.now(timezone.utc) - timedelta(hours=24)
    return db.scalar(select(func.count(Application.id)).where(
        Application.user_id == user_id, Application.status.in_(("applied", "incomplete")),
        Application.applied_at >= since)) or 0


def _is_duplicate(db: Session, user_id: int, posting: Posting, exclude_app_id: int) -> bool:
    rows = db.scalars(select(Application).join(Posting).where(
        Application.user_id == user_id, Application.id != exclude_app_id,
        Application.status.notin_(REAPPLYABLE),
        (Posting.url_key == posting.url_key) | (Posting.role_key == posting.role_key))).all()
    return bool(rows)


def _upsert_posting(db: Session, user_id: int, pd: PostingData) -> tuple[Posting, bool]:
    key = canon_url(pd.url) or pd.url
    row = db.scalar(select(Posting).where(Posting.user_id == user_id, Posting.url_key == key))
    if row:
        if pd.description and not row.description:
            row.description = pd.description
            row.contact_emails = extract_emails(pd.description)
        return row, False
    row = Posting(user_id=user_id, source=pd.source, external_id=pd.external_id, url=pd.url, url_key=key,
                  role_key=role_key(pd.company, pd.title), company=pd.company, title=pd.title,
                  location=pd.location, salary=pd.salary, experience=pd.experience, posted=pd.posted,
                  easy_apply=pd.easy_apply, apply_url=pd.apply_url, description=pd.description,
                  raw={**pd.raw, "skills": pd.skills},
                  contact_emails=extract_emails(f"{pd.description}\n{pd.raw.get('snippet', '')}"))
    db.add(row)
    db.flush()
    return row, True


def _posting_dict(p: Posting) -> dict:
    return {"id": p.id, "title": p.title, "company": p.company, "location": p.location,
            "salary": p.salary, "experience": p.experience, "posted": p.posted,
            "skills": (p.raw or {}).get("skills", []), "description": p.description[:3000],
            "snippet": (p.raw or {}).get("snippet", "")}


def _human_task(db: Session, user_id: int, kind: str, title: str, payload: dict, app_id: int | None = None) -> HumanTask:
    existing = db.scalar(select(HumanTask).where(HumanTask.user_id == user_id, HumanTask.kind == kind,
                                                 HumanTask.title == title, HumanTask.resolved.is_(False)))
    if existing:
        return existing
    t = HumanTask(user_id=user_id, kind=kind, title=title, payload=payload, application_id=app_id)
    db.add(t)
    db.flush()
    return t


def global_paused(db: Session) -> bool:
    f = db.get(GlobalFlag, "paused")
    return bool(f and f.value == "1")


async def run_cycle(user_id: int, trigger: str = "schedule", max_applications: int | None = None) -> int:
    db = SessionLocal()
    run = Run(user_id=user_id, trigger=trigger)
    db.add(run)
    db.commit()
    rlog = RunLogger(settings.user_dir(user_id) / "runs" / f"run-{run.id}.log")
    run.log_path = str(rlog.path)
    counts: dict = {"scanned": {}, "new": 0, "shortlisted": 0, "rejected": 0, "needs_scoring": 0,
                    "applied": 0, "skipped": 0, "needs_human": 0, "incomplete": 0, "expired": 0,
                    "failed": 0, "dry_run": 0, "external": 0, "emailed": 0, "emails_drafted": 0, "inbox": {}, "mail": {}}
    try:
        await asyncio.wait_for(_cycle(db, run, user_id, counts, rlog, max_applications),
                               timeout=settings.run_timeout_minutes * 60)
        run.status = "done"
    except asyncio.TimeoutError:
        run.status = "aborted"
        rlog(f"TIMED OUT after {settings.run_timeout_minutes} minutes")
    except _Abort as e:
        run.status = "aborted"
        rlog(f"ABORTED: {e}")
    except Exception as e:
        run.status = "failed"
        rlog(f"FAILED: {e}\n{traceback.format_exc()}")
    finally:
        run.counts = counts
        run.ended_at = utcnow()
        run.report = _report(counts, rlog)
        db.commit()
        db.close()
    return run.id


class _Abort(Exception):
    pass


async def _cycle(db: Session, run: Run, user_id: int, counts: dict, rlog: RunLogger,
                 max_applications: int | None) -> None:
    user = db.get(User, user_id)
    if not user or not user.profile:
        raise _Abort("user or profile missing")
    prof = Profile.model_validate(user.profile.data)
    if global_paused(db):
        raise _Abort("global kill switch is on")
    if user.paused:
        raise _Abort(f"user paused: {user.pause_reason}")
    missing = prof.ready_for_autonomy()
    if missing:
        _human_task(db, user_id, "setup", "Complete your profile before the agent can run",
                    {"missing": missing})
        db.commit()
        raise _Abort(f"profile incomplete: {', '.join(missing)}")
    resume = db.scalar(select(Resume).where(Resume.user_id == user_id, Resume.is_primary.is_(True))) or \
        db.scalar(select(Resume).where(Resume.user_id == user_id).order_by(Resume.id.desc()))
    if not resume or not Path(resume.path).exists():
        _human_task(db, user_id, "setup", "Upload a résumé before the agent can apply", {})
        db.commit()
        raise _Abort("no résumé on file")
    mode = prof.submission.mode
    cap = min(prof.submission.daily_cap, max_applications or prof.submission.daily_cap)
    rlog(f"mode={mode} cap={cap} portals={prof.submission.portals} ats={prof.submission.ats_enabled}")

    facts = _facts(db, user_id)
    evidence_dir = settings.user_dir(user_id) / "evidence"
    adapters = adapters_for(db, user_id)

    # Re-arm applications whose human task was answered since the last run.
    for app in db.scalars(select(Application).where(Application.user_id == user_id,
                                                    Application.status == "needs_human")).all():
        open_tasks = db.scalar(select(func.count(HumanTask.id)).where(
            HumanTask.application_id == app.id, HumanTask.resolved.is_(False)))
        if not open_tasks:
            app.move("shortlisted", "human task resolved; retrying")
    db.commit()

    async with BrowserSession(user_id) as browser:
        # ---- Discover ------------------------------------------------------------
        discovered: list[PostingData] = []
        logged_in_portals: set[str] = set()
        for name in prof.submission.portals:
            adapter = adapters.get(name)
            if not adapter:
                continue
            ps = db.scalar(select(PortalSession).where(PortalSession.user_id == user_id, PortalSession.portal == name))
            if not ps:
                ps = PortalSession(user_id=user_id, portal=name)
                db.add(ps)
            page = await browser.page(name)
            try:
                logged_in = await adapter.is_logged_in(page)
            except Exception as e:
                rlog(f"{name}: login check failed: {e}")
                logged_in = False
            ps.last_checked = utcnow()
            if not logged_in:
                ps.status = "expired" if ps.status == "connected" else ps.status
                _human_task(db, user_id, "login", f"Log in to {name}", {"portal": name, "url": adapter.login_url})
                db.commit()
                # A dry run never submits, so public search pages are enough to exercise
                # discovery and scoring before the user has logged in anywhere.
                if not (mode == "dry_run" and getattr(adapter, "public_search", False)):
                    rlog(f"{name}: not logged in — skipped (login task created)")
                    continue
                rlog(f"{name}: not logged in — dry_run continues on the public search page")
            else:
                ps.status = "connected"
                logged_in_portals.add(name)
                db.commit()
            try:
                rows = await adapter.search(page, prof)
            except PermissionError as e:
                ps.status = "expired"
                _human_task(db, user_id, "login", f"Log in to {name}", {"portal": name, "url": adapter.login_url})
                rlog(f"{name}: {e}")
                db.commit()
                continue
            except Exception as e:
                rlog(f"{name}: search failed: {e}")
                continue
            counts["scanned"][name] = len(rows)
            rlog(f"{name}: {len(rows)} postings")
            discovered.extend(rows)
            await humanize.pause(2, 4)

        if prof.submission.ats_enabled and prof.watched_companies:
            try:
                rows = await boards.discover_boards(prof.watched_companies, prof.preferences.target_roles)
                counts["scanned"]["ats-boards"] = len(rows)
                rlog(f"ats boards: {len(rows)} postings from {len(prof.watched_companies)} companies")
                discovered.extend(rows)
            except Exception as e:
                rlog(f"ats boards failed: {e}")

        # Job-alert mail is a discovery source too: every job link in it enters the funnel.
        gtok = db.scalar(select(OAuthToken).where(OAuthToken.user_id == user_id, OAuthToken.provider == "gmail"))
        if gtok:
            try:
                rows = await alerts.discover_from_alerts(db, user_id, gtok, rlog)
                counts["scanned"]["mail-alerts"] = len(rows)
                discovered.extend(rows)
                db.commit()
            except Exception as e:
                rlog(f"mail alerts failed: {type(e).__name__}: {str(e)[:160]}")

        # ---- Persist + dedupe -------------------------------------------------------
        new_apps: list[Application] = []
        for pd in discovered:
            if not pd.url or (not pd.title and not pd.raw.get("from_alert")):
                continue
            posting, created = _upsert_posting(db, user_id, pd)
            app = db.scalar(select(Application).where(Application.user_id == user_id, Application.posting_id == posting.id))
            if app:
                continue
            app = Application(user_id=user_id, posting_id=posting.id, status="discovered")
            app.history = [{"at": utcnow().isoformat(timespec="seconds"), "status": "discovered", "note": pd.source}]
            db.add(app)
            db.flush()
            if _is_duplicate(db, user_id, posting, app.id):
                app.move("skipped", "duplicate: already applied to this role at this company")
                counts["skipped"] += 1
            else:
                new_apps.append(app)
        counts["new"] = len(new_apps)
        db.commit()
        # Alert links arrive as bare ids: read title, company and text on the portal before scoring.
        fetched = 0
        for app in new_apps:
            p = app.posting
            if p.description or not (p.raw or {}).get("from_alert") or fetched >= 15:
                continue
            adapter = adapters.get(p.source)
            if not adapter or (p.source not in logged_in_portals and not getattr(adapter, "public_search", False)):
                continue
            try:
                page = await browser.page(p.source)
                p.description = await adapter.fetch_description(page, PostingData(source=p.source, url=p.url, external_id=p.external_id))
                t, c = alerts.title_company_from_page_title(p.source, await page.title())
                p.title, p.company = p.title or t, p.company or c
                p.role_key = role_key(p.company, p.title)
                p.contact_emails = extract_emails(p.description)
                fetched += 1
                await humanize.pause(1.5, 3)
            except Exception as e:
                rlog(f"#{app.id} alert posting read failed: {type(e).__name__}: {str(e)[:120]}")
        db.commit()
        rlog(f"{len(new_apps)} new postings to score")

        # ---- Score ------------------------------------------------------------------
        if new_apps:
            by_id = {a.posting_id: a for a in new_apps}
            scored = await score_postings([_posting_dict(a.posting) for a in new_apps], prof,
                                          prof.submission.score_threshold)
            for s in scored:
                app = by_id[s["id"]]
                app.score, app.why, app.breakdown = s.get("score"), s.get("why", ""), s.get("breakdown", {})
                if s["verdict"] == "shortlist":
                    app.move("shortlisted", f"score {s['score']} via {s.get('scored_by', '')}")
                    counts["shortlisted"] += 1
                elif s["verdict"] == "rejected":
                    app.move("skipped", f"rejected: {s.get('why', '')}")
                    counts["rejected"] += 1
                else:
                    counts["needs_scoring"] += 1
                    app.notes = "needs_scoring: no LLM tier available"
            db.commit()
            if counts["needs_scoring"]:
                rlog(f"{counts['needs_scoring']} postings could not be scored (LLM unavailable) — left as discovered")

        # ---- Apply ------------------------------------------------------------------
        queue = db.scalars(select(Application).where(Application.user_id == user_id, Application.status == "shortlisted")
                           .order_by(Application.score.desc().nullslast(), Application.id)).all()
        # Applications the user already approved go first; they must not lose their slot
        # to a newly discovered posting that happens to score higher.
        queue.sort(key=lambda a: (0 if (a.answers or {}).get("_approved") else 1, -(a.score or 0), a.id))
        rlog(f"{len(queue)} shortlisted in queue ({sum(1 for a in queue if (a.answers or {}).get('_approved'))} approved)")
        attempted = 0
        for app in queue:
            if global_paused(db) or db.get(User, user_id).paused:
                raise _Abort("paused mid-run")
            applied_today = _applied_today(db, user_id)
            if applied_today >= cap or attempted >= cap:
                rlog(f"cap reached (applied today {applied_today}, attempted this run {attempted}, cap {cap}); "
                     "leaving the rest shortlisted")
                break
            attempted += 1
            posting = app.posting
            adapter = adapters.get(posting.source)
            gate = GateContext(mode=mode, applied_today=applied_today, daily_cap=cap,
                               is_duplicate=_is_duplicate(db, user_id, posting, app.id),
                               approved_by_human=bool((app.answers or {}).get("_approved")),
                               known_terms=known_answer_terms(prof, [p for p, _ in facts]))
            app.move("applying", posting.source)
            db.commit()

            async def _answer(q: str, options: list[str] | None, _prof=prof, _facts=facts) -> str:
                return await answers_mod.answer_question(q, _prof, _facts, options)

            async def _why(_p=posting, _prof=prof, _facts=facts) -> str | None:
                return await answers_mod.draft_why_role(_prof, _facts, _p.company, _p.title, _p.description)

            ctx = ApplyContext(profile=prof, resume_path=resume.path, gate=gate, answer=_answer, why_role=_why,
                               evidence_dir=evidence_dir, tag=f"app-{app.id}", log=rlog, facts=facts)
            try:
                if adapter:
                    page = await browser.page(posting.source)
                    if not posting.description:
                        try:
                            posting.description = await adapter.fetch_description(page, PostingData(
                                source=posting.source, url=posting.url, external_id=posting.external_id))
                            posting.contact_emails = extract_emails(posting.description)
                            db.commit()
                        except Exception as e:
                            rlog(f"#{app.id} description fetch failed: {e}")
                    pd = PostingData(source=posting.source, url=posting.url, title=posting.title,
                                     company=posting.company, external_id=posting.external_id,
                                     description=posting.description, apply_url=posting.apply_url)
                    res = await adapter.apply(page, pd, ctx)
                    if res.outcome == "external":
                        res = await _apply_on_company_site(browser, posting, res, ctx, facts, prof, rlog, app.id)
                else:
                    # ATS board posting: apply directly on the ATS.
                    res = await apply_generic(await browser.page("ats"), posting.apply_url or posting.url, ctx, facts)
            except Exception as e:
                res = ApplyResult("failed", f"exception: {type(e).__name__}: {str(e)[:160]}")
                rlog(f"#{app.id} exception\n{traceback.format_exc()}")

            _record(db, user_id, app, res, mode, resume.filename, counts, rlog)
            db.commit()
            try:
                await _maybe_email(db, user_id, app, res.outcome, prof, facts, resume, mode, counts, rlog)
            except Exception as e:
                rlog(f"#{app.id} email step failed: {type(e).__name__}: {str(e)[:160]}")
            db.commit()
            await humanize.long_pause()

        # ---- Track ------------------------------------------------------------------
        try:
            counts["inbox"] = await track.triage_inbox(db, user_id, rlog)
        except Exception as e:
            rlog(f"inbox triage failed: {e}")
            counts["inbox"] = {"error": str(e)[:160]}
        try:
            counts["portal_status"] = await track.portal_statuses(db, user_id, browser, prof, rlog)
        except Exception as e:
            rlog(f"portal status scrape failed: {e}")
        db.commit()
        try:
            counts["mail"] = await followup.mail_cycle(db, user_id, prof, facts, mode, rlog)
        except Exception as e:
            rlog(f"follow-up step failed: {type(e).__name__}: {str(e)[:160]}")
        db.commit()


def _manual(reason: str, url: str, evidence: list[str] | None = None, answers: dict | None = None) -> ApplyResult:
    return ApplyResult("needs_human", reason, evidence=evidence or [], answers=answers or {}, external_url=url,
                       pending_question={"question": "manual apply (company site)", "options": [], "url": url})


async def _apply_on_company_site(browser: BrowserSession, posting: Posting, res: ApplyResult, ctx: ApplyContext,
                                 facts: list[tuple[str, str]], prof: Profile, rlog: RunLogger, app_id: int) -> ApplyResult:
    """A portal handed us off to the company's own site: apply there with the generic form
    filler. Whatever cannot be completed becomes a manual task holding the exact link,
    so the posting is never silently dropped."""
    url = res.external_url
    if url:
        posting.apply_url = url
    if not url:
        return _manual("off-site posting but the company link could not be read — apply manually", posting.url, res.evidence)
    if not prof.submission.ats_enabled:
        return _manual("off-site posting; applying on company sites is off in Settings — apply manually", url, res.evidence)
    rlog(f"#{app_id} off-site -> {url}")
    try:
        out = await apply_generic(await browser.page("ats"), url, ctx, facts)
    except Exception as e:
        out = ApplyResult("failed", f"exception: {type(e).__name__}: {str(e)[:160]}", external_url=url)
    if out.outcome == "failed":
        out = _manual(f"company site: {out.reason} — apply manually", out.external_url or url, out.evidence, out.answers)
    out.evidence = [*res.evidence, *out.evidence]
    out.external_url = out.external_url or url
    return out


async def _maybe_email(db: Session, user_id: int, app: Application, portal_outcome: str, prof: Profile,
                       facts: list[tuple[str, str]], resume: Resume, mode: str, counts: dict, rlog: RunLogger) -> None:
    """E-mail the recruiter address found in the posting, under the user's policy and mode."""
    posting = app.posting
    policy = prof.submission.email_applications
    to, why = outbound.should_email(policy, portal_outcome, posting.contact_emails or [],
                                    outbound.already_mailed(db, user_id, posting.role_key))
    if not to:
        if posting.contact_emails and policy != "off":
            rlog(f"#{app.id} email: {why}")
        return
    cfg = outbound.resolve_sender(db, user_id, prof.identity.full_name)
    if not cfg:
        _human_task(db, user_id, "setup", "Add your e-mail account in Settings so the agent can e-mail recruiters it finds in postings",
                    {"page": "/settings"})
        rlog(f"#{app.id} email: recruiter address found ({to}) but no e-mail account is configured")
        return
    subject, body, by = await outbound.draft(prof, facts, posting.company, posting.title, posting.description)
    rec = OutboundEmail(user_id=user_id, application_id=app.id, to_addr=to, subject=subject, body=body,
                        resume_name=resume.filename)
    db.add(rec)
    db.flush()
    if mode == "dry_run":
        rec.status = "draft"
        counts["emails_drafted"] += 1
        app.move(app.status, f"dry_run: drafted e-mail to {to}")
    elif mode == "approve_each" and not (app.answers or {}).get("_approved"):
        rec.status = "awaiting_approval"
        counts["needs_human"] += 1
        _human_task(db, user_id, "review", f"Approve e-mail application: {posting.company} — {posting.title}",
                    {"email": {"to": to, "subject": subject, "body": body, "outbound_id": rec.id, "resume": resume.filename},
                     "url": posting.url, "company": posting.company, "title": posting.title}, app.id)
        if app.status != "applied":
            app.move("needs_human", f"e-mail to {to} awaiting your approval")
    else:
        if await asyncio.to_thread(outbound.deliver, rec, cfg, resume.path):
            counts["emailed"] += 1
            app.move("applied", f"e-mailed application to {to}" if app.status != "applied" else f"also e-mailed {to}")
        else:
            counts["failed"] += 1
            app.move(app.status, f"e-mail to {to} failed: {rec.error}")
    app.submission = {**(app.submission or {}),
                      "email": {"to": to, "subject": subject, "drafted_by": by, "outbound_id": rec.id, "status": rec.status,
                                "via": "gmail" if isinstance(cfg, outbound.GmailSender) else "smtp",
                                "at": utcnow().isoformat(timespec="seconds")}}
    rlog(f"#{app.id} email -> {to}: {rec.status} (drafted by {by})")


def _record(db: Session, user_id: int, app: Application, res: ApplyResult, mode: str, resume_name: str,
            counts: dict, rlog: RunLogger) -> None:
    app.answers = {**(app.answers or {}), **(res.answers or {})}
    app.evidence = list(dict.fromkeys([*(app.evidence or []), *[e for e in res.evidence if e]]))
    app.mode_at_submit = mode
    app.resume_used = resume_name
    o = res.outcome
    posting = app.posting
    url = res.external_url or posting.url
    channel = ("company_site" if res.external_url and canon_url(res.external_url) != canon_url(posting.url)
               else posting.source)
    confirmed = o == "applied" and bool(res.confirmation or "confirmation" in res.reason)
    app.submission = {**(app.submission or {}), "channel": channel, "url": url, "mode": mode, "outcome": o,
                      "at": utcnow().isoformat(timespec="seconds"), "reason": res.reason[:300], "resume": resume_name,
                      "confirmation": res.confirmation, "evidence": [e for e in res.evidence if e],
                      "answers": {k: v for k, v in (res.answers or {}).items() if not str(k).startswith("_")},
                      "warns": res.warns, "blocks": res.blocks,
                      "verdict": "confirmed" if confirmed else ("unconfirmed" if o in ("applied", "incomplete") else o)}
    if o == "applied":
        app.move("applied", res.reason); counts["applied"] += 1
    elif o == "incomplete":
        app.move("incomplete", res.reason); counts["incomplete"] += 1
    elif o == "expired":
        app.move("expired", res.reason); counts["expired"] += 1
    elif o == "dry_run":
        app.move("shortlisted", f"dry_run: {res.reason}"); counts["dry_run"] += 1
    elif o == "needs_human":
        app.move("needs_human", res.reason); counts["needs_human"] += 1
        q = res.pending_question or {"question": res.reason, "options": []}
        kind = "captcha" if q.get("question") == "captcha" else ("review" if "manual apply" in q.get("question", "") else "question")
        _human_task(db, user_id, kind, q["question"][:200],
                    {"options": q.get("options", []), "url": q.get("url") or app.posting.url,
                     "company": app.posting.company, "title": app.posting.title}, app.id)
    elif o == "skipped" and res.reason.startswith("approve_each"):
        app.move("needs_human", "awaiting approval"); counts["needs_human"] += 1
        _human_task(db, user_id, "review", f"Approve application: {app.posting.company} — {app.posting.title}",
                    {"answers": res.answers, "evidence": res.evidence, "url": app.posting.url}, app.id)
    elif o in ("skipped", "external"):
        app.move("skipped", res.reason); counts["skipped"] += 1
    else:
        app.move("skipped", f"failed: {res.reason}"); counts["failed"] += 1
    if res.warns:
        app.notes = (app.notes + " | WARN " + "; ".join(res.warns)).strip(" |")
    rlog(f"#{app.id} {app.posting.company} — {app.posting.title}: {o} ({res.reason[:120]})")


def _report(counts: dict, rlog: RunLogger) -> str:
    scanned = ", ".join(f"{k}: {v}" for k, v in counts.get("scanned", {}).items()) or "nothing scanned"
    inbox = counts.get("inbox") or {}
    lines = [
        f"Scanned — {scanned}",
        f"New postings: {counts['new']} · shortlisted {counts['shortlisted']} · rejected {counts['rejected']}"
        f" · unscored {counts['needs_scoring']}",
        f"Applied: {counts['applied']} · incomplete {counts['incomplete']} · dry-run {counts['dry_run']}",
        f"Skipped: {counts['skipped']} · needs human {counts['needs_human']} · expired {counts['expired']}"
        f" · failed {counts['failed']}",
        f"E-mail: sent {counts.get('emailed', 0)} · drafted {counts.get('emails_drafted', 0)}",
        "Inbox: " + (", ".join(f"{k} {v}" for k, v in inbox.items()) if inbox else "not triaged"),
        "Follow-ups: " + (", ".join(f"{k} {v}" for k, v in (counts.get("mail") or {}).get("follow_ups", {}).items()) or "none due"),
    ]
    return "\n".join(lines)
