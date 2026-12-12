from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import current_user, ws_user
from app.browser.remote import FRAME_INTERVAL, hub
from app.browser.session import BROWSER_LOCK, BrowserSession
from app.db.models import HumanTask, PortalSession, User, utcnow
from app.db.session import SessionLocal, get_db
from app.portals.registry import ADAPTERS, PORTAL_NAMES

router = APIRouter(prefix="/api", tags=["portals"])


@router.get("/portals")
def list_portals(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = {r.portal: r for r in db.scalars(select(PortalSession).where(PortalSession.user_id == user.id)).all()}
    return [{"portal": n, "status": rows[n].status if n in rows else "never",
             "last_checked": rows[n].last_checked if n in rows else None,
             "login_url": ADAPTERS[n].login_url} for n in PORTAL_NAMES]


@router.post("/portals/{portal}/connect")
async def connect(portal: str, user: User = Depends(current_user)):
    """Open the user's agent browser on the portal's login page for remote driving."""
    if portal not in ADAPTERS:
        raise HTTPException(404, "unknown portal")
    if BROWSER_LOCK.locked() and user.id not in hub.sessions:
        raise HTTPException(409, "the agent browser is busy with a run; try again in a few minutes")
    await hub.open(user.id, ADAPTERS[portal].login_url, purpose=f"login:{portal}")
    return {"ws": f"/api/remote/ws", "portal": portal}


@router.post("/remote/open")
async def remote_open(body: dict, user: User = Depends(current_user)):
    url = str(body.get("url") or "about:blank")
    if BROWSER_LOCK.locked() and user.id not in hub.sessions:
        raise HTTPException(409, "the agent browser is busy with a run; try again in a few minutes")
    await hub.open(user.id, url, purpose=str(body.get("purpose") or "manual"))
    return {"ws": "/api/remote/ws"}


@router.post("/remote/close")
async def remote_close(user: User = Depends(current_user)):
    await hub.close(user.id)
    return {"ok": True}


@router.post("/portals/{portal}/check")
async def check(portal: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if portal not in ADAPTERS:
        raise HTTPException(404)
    rs = hub.sessions.get(user.id)
    error = ""
    try:
        if rs:
            # Use a fresh tab: the remote tab may be mid-navigation from the user's clicks.
            ok = await ADAPTERS[portal].is_logged_in(await rs.session.page(f"check-{portal}"))
        else:
            if BROWSER_LOCK.locked():
                raise HTTPException(409, "agent browser busy")
            async with BrowserSession(user.id) as b:
                ok = await ADAPTERS[portal].is_logged_in(await b.page(portal))
    except HTTPException:
        raise
    except Exception as e:  # a flaky navigation must not read as "logged out" silently
        ok, error = False, f"{type(e).__name__}: {str(e)[:120]}"
    row = db.scalar(select(PortalSession).where(PortalSession.user_id == user.id, PortalSession.portal == portal))
    if not row:
        row = PortalSession(user_id=user.id, portal=portal)
        db.add(row)
    row.status, row.last_checked = ("connected" if ok else "expired"), utcnow()
    if ok:
        for t in db.scalars(select(HumanTask).where(HumanTask.user_id == user.id, HumanTask.kind == "login",
                                                    HumanTask.resolved.is_(False))).all():
            if (t.payload or {}).get("portal") == portal:
                t.resolved, t.resolved_at, t.resolution = True, utcnow(), {"by": "check"}
    db.commit()
    return {"portal": portal, "logged_in": ok, "error": error}


@router.websocket("/remote/ws")
async def remote_ws(ws: WebSocket):
    user = ws_user(ws)
    if not user:
        await ws.close(code=4401)
        return
    rs = hub.sessions.get(user.id)
    if not rs:
        await ws.accept()
        await ws.send_text(json.dumps({"type": "error", "message": "no remote session; call connect first"}))
        await ws.close()
        return
    await ws.accept()
    rs.clients += 1

    async def frames():
        while True:
            try:
                b64 = await hub.frame(rs)
                await ws.send_text(json.dumps({"type": "frame", "jpeg": b64, "url": hub.current_url(rs)}))
            except Exception:
                break
            await asyncio.sleep(FRAME_INTERVAL)

    task = asyncio.create_task(frames())
    try:
        while True:
            msg = await ws.receive_text()
            try:
                ev = json.loads(msg)
            except ValueError:
                continue
            await hub.handle_event(rs, ev)
    except WebSocketDisconnect:
        pass
    finally:
        task.cancel()
        rs.clients = max(0, rs.clients - 1)
        hub._touch(rs)
