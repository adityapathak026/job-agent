from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

import asyncio

from app.api import auth, email, gmail, portals, profile, runs, telegram as telegram_api
from app.browser.remote import hub
from app.notify import telegram
from app.db.session import init_db
from app.worker import scheduler

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
STATIC = Path(__file__).parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    scheduler.start()
    poller = asyncio.create_task(telegram.poll_forever()) if telegram.enabled() else None
    yield
    if poller:
        poller.cancel()
    scheduler.scheduler.shutdown(wait=False)
    # Take the remote browsers down with the server; otherwise they outlive it holding the profile lock.
    await hub.close_all()


app = FastAPI(title="job-agent", lifespan=lifespan)
for r in (auth.router, profile.router, portals.router, runs.router, gmail.router, email.router, telegram_api.router):
    app.include_router(r)


@app.get("/api/health")
def health():
    return {"ok": True}


if (STATIC / "index.html").exists():
    app.mount("/assets", StaticFiles(directory=STATIC / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        f = STATIC / path
        if path and f.is_file():
            return FileResponse(f)
        return FileResponse(STATIC / "index.html")
