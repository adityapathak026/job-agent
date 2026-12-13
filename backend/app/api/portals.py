from __future__ import annotations

import asyncio
import json

import re

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import current_user, ws_user
from app.browser.remote import FRAME_INTERVAL, hub
from app.browser.session import BROWSER_LOCK, BrowserSession
from app.core.profile_schema import Profile
from app.db.models import CustomPortal, HumanTask, PortalSession, User, utcnow
from app.db.session import SessionLocal, get_db
from app.portals.registry import ADAPTERS, adapters_for

router = APIRouter(prefix="/api", tags=["portals"])


@router.get("/portals")
def list_portals(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = {r.portal: r for r in db.scalars(select(PortalSession).where(PortalSession.user_id == user.id)).all()}
    custom = {c.name: c for c in db.scalars(select(CustomPortal).where(CustomPortal.user_id == user.id)).all()}
    out = []
    for n, a in adapters_for(db, user.id).items():
        c = custom.get(n)
        out.append({"portal": n, "label": getattr(a, "label", n), "status": rows[n].status if n in rows else "never",
                    "last_checked": rows[n].last_checked if n in rows else None, "login_url": a.login_url,
                    "custom": c is not None, "id": c.id if c else None, "search_url": c.search_url if c else "",
                    "needs_login": bool(a.login_url), "note": rows[n].note if n in rows else "",
                    "health": (rows[n].health or {}) if n in rows else {}})
    return out


class CustomPortalIn(BaseModel):
    label: str
    search_url: str
    login_url: str = ""


def _slug(label: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-")[:32] or "portal"


def _set_portals(user: User, fn) -> None:
    prof = Profile.model_validate(user.profile.data or {})
    prof.submission.portals = fn(list(prof.submission.portals))
    user.profile.data = prof.model_dump()


@router.post("/portals/custom")
def add_custom_portal(body: CustomPortalIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Add any job board: a results URL with {query} (and optionally {location}) in it."""
    url = body.search_url.strip()
    if not url.lower().startswith(("http://", "https://")) or "{query}" not in url:
        raise HTTPException(400, "search_url must start with http(s):// and contain {query} where the search term goes")
    if body.login_url and not body.login_url.lower().startswith(("http://", "https://")):
        raise HTTPException(400, "login_url must start with http(s)://")
    name = _slug(body.label)
    if name in ADAPTERS:
        raise HTTPException(400, f"{name} is a built-in portal")
    if db.scalar(select(CustomPortal).where(CustomPortal.user_id == user.id, CustomPortal.name == name)):
        raise HTTPException(400, "you already have a portal with that name")
    row = CustomPortal(user_id=user.id, name=name, label=body.label.strip()[:64], search_url=url,
                       login_url=body.login_url.strip())
    db.add(row)
    _set_portals(user, lambda ps: ps if name in ps else [*ps, name])
    db.commit()
    return {"id": row.id, "portal": name, "label": row.label}


@router.delete("/portals/custom/{pid}")
def delete_custom_portal(pid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    row = db.get(CustomPortal, pid)
    if not row or row.user_id != user.id:
        raise HTTPException(404)
    name = row.name
    db.delete(row)
    for ps in db.scalars(select(PortalSession).where(PortalSession.user_id == user.id, PortalSession.portal == name)).all():
        db.delete(ps)
    _set_portals(user, lambda ps: [p for p in ps if p != name])
    db.commit()
    return {"ok": True}


@router.post("/portals/{portal}/resume")
def resume_portal(portal: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Lift a stop-loss pause. The next run (or Check) verifies the session as usual."""
    from app.core import portal_health
    row = db.scalar(select(PortalSession).where(PortalSession.user_id == user.id, PortalSession.portal == portal))
    if not row:
        raise HTTPException(404)
    row.health = portal_health.resume(row.health)
    row.status, row.note = "expired", ""
    for t in db.scalars(select(HumanTask).where(HumanTask.user_id == user.id, HumanTask.kind == "setup", HumanTask.resolved.is_(False))).all():
        if (t.payload or {}).get("portal") == portal:
            t.resolved, t.resolved_at, t.resolution = True, utcnow(), {"resumed": True}
    db.commit()
    return {"portal": portal, "status": row.status}


@router.post("/portals/{portal}/connect")
async def connect(portal: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Open the user's agent browser on the portal's login page for remote driving."""
    adapters = adapters_for(db, user.id)
    if portal not in adapters:
        raise HTTPException(404, "unknown portal")
    if BROWSER_LOCK.locked() and user.id not in hub.sessions:
        raise HTTPException(409, "the agent browser is busy with a run; try again in a few minutes")
    a = adapters[portal]
    await hub.open(user.id, a.login_url or getattr(a, "home_url", "") or "about:blank", purpose=f"login:{portal}")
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
    adapters = adapters_for(db, user.id)
    if portal not in adapters:
        raise HTTPException(404)
    rs = hub.sessions.get(user.id)
    error = ""
    try:
        if rs:
            # Use a fresh tab: the remote tab may be mid-navigation from the user's clicks.
            ok = await adapters[portal].is_logged_in(await rs.session.page(f"check-{portal}"))
        else:
            if BROWSER_LOCK.locked():
                raise HTTPException(409, "agent browser busy")
            async with BrowserSession(user.id) as b:
                ok = await adapters[portal].is_logged_in(await b.page(portal))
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
