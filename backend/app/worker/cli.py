"""Operator CLI: run a cycle, triage an inbox, list users — without the dashboard."""

from __future__ import annotations

import asyncio

import typer
from sqlalchemy import select

from app.db.models import GlobalFlag, Run, User
from app.db.session import SessionLocal, init_db
from app.pipeline.cycle import run_cycle

cli = typer.Typer(help="job-agent operator commands")


@cli.command()
def users():
    init_db()
    with SessionLocal() as db:
        for u in db.scalars(select(User)).all():
            typer.echo(f"{u.id}\t{u.email}\tpaused={u.paused}\tadmin={u.is_admin}")


@cli.command("run")
def run(user_id: int, max_applications: int = typer.Option(None, help="cap for this run")):
    init_db()
    rid = asyncio.run(run_cycle(user_id, trigger="manual", max_applications=max_applications))
    with SessionLocal() as db:
        r = db.get(Run, rid)
        typer.echo(f"run #{rid} {r.status}\n{r.report}\nlog: {r.log_path}")


@cli.command()
def pause(on: bool = True):
    """Global kill switch."""
    init_db()
    with SessionLocal() as db:
        f = db.get(GlobalFlag, "paused") or GlobalFlag(key="paused")
        f.value = "1" if on else "0"
        db.add(f)
        db.commit()
    typer.echo(f"global paused = {on}")


@cli.command("seed-demo")
def seed_demo(email: str = "demo@example.com", password: str = "demo-demo-1"):
    """Create a DEMO account with three weeks of plausible, labelled activity (dry_run mode)."""
    from app.worker.seed_demo import seed
    init_db()
    with SessionLocal() as db:
        n = seed(db, email, password)
    typer.echo(f"seeded {n} demo applications for {email} / {password} (mode: dry_run)")


@cli.command()
def llm():
    from app.llm.router import health
    typer.echo(asyncio.run(health()))


if __name__ == "__main__":
    cli()
