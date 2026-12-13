"""In-process scheduler. Each user's cycle fires once a day at the configured local
time; the browser lock serialises them. A cloud cron cannot reach the per-user browser
profiles, so the scheduler lives next to them."""

from __future__ import annotations

import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import select

from app.config import settings
from app.db.models import User
from app.db.session import SessionLocal
from app.pipeline.cycle import global_paused, run_cycle

log = logging.getLogger(__name__)
scheduler = AsyncIOScheduler(timezone="Asia/Kolkata")


async def daily_cycles() -> None:
    db = SessionLocal()
    try:
        if global_paused(db):
            log.info("scheduler: global pause on — skipping all users")
            return
        users = db.scalars(select(User).where(User.paused.is_(False))).all()
    finally:
        db.close()
    for u in users:
        try:
            rid = await run_cycle(u.id, trigger="schedule")
            log.info("scheduler: user %s run %s done", u.id, rid)
        except Exception as e:
            log.exception("scheduler: user %s failed: %s", u.id, e)


async def weekly_digests() -> None:
    """Runs every evening; sends the digest to users whose chosen weekday it is."""
    from datetime import datetime, timezone

    from app.core.profile_schema import Profile
    from app.db.models import OutboundEmail
    from app.pipeline.digest import digest_due, send_digest
    db = SessionLocal()
    try:
        now = datetime.now(timezone.utc)
        for u in db.scalars(select(User)).all():
            prof = Profile.model_validate(u.profile.data or {}) if u.profile else Profile()
            last = db.scalar(select(OutboundEmail.sent_at).where(OutboundEmail.user_id == u.id, OutboundEmail.kind == "digest",
                                                                 OutboundEmail.status == "sent").order_by(OutboundEmail.id.desc()))
            if last and last.tzinfo is None:
                last = last.replace(tzinfo=timezone.utc)
            if digest_due(prof, now.astimezone(), last):
                try:
                    await send_digest(db, u)
                    log.info("digest sent to user %s", u.id)
                except Exception as e:
                    log.exception("digest for user %s failed: %s", u.id, e)
    finally:
        db.close()


def start() -> None:
    scheduler.add_job(daily_cycles, CronTrigger(hour=settings.cycle_hour_local, minute=settings.cycle_minute_local),
                      id="daily", replace_existing=True, misfire_grace_time=3600)
    scheduler.add_job(weekly_digests, CronTrigger(hour=18, minute=0), id="digest", replace_existing=True, misfire_grace_time=3600)
    scheduler.start()
    log.info("scheduler armed for %02d:%02d Asia/Kolkata daily", settings.cycle_hour_local, settings.cycle_minute_local)
