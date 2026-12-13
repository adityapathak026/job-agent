"""Remote browser: lets a user drive their own agent browser from the dashboard.

Used for the one-time portal logins (OTP, 2FA), captchas, and anything else the
agent hands off. The worker streams JPEG frames over a WebSocket and relays
mouse/keyboard events into the Playwright page. No credentials ever pass through
the server's storage — they are typed into the portal's own page."""

from __future__ import annotations

import asyncio
import base64
import logging
from dataclasses import dataclass, field

from playwright.async_api import Page

from app.browser.session import BrowserSession

log = logging.getLogger(__name__)
FRAME_INTERVAL = 0.5


@dataclass
class RemoteSession:
    user_id: int
    session: BrowserSession
    page: Page
    idle_task: asyncio.Task | None = None
    clients: int = 0
    purpose: str = ""
    meta: dict = field(default_factory=dict)


class RemoteHub:
    """At most one live remote session per user; idle sessions are closed after a while
    so the browser lock is not held hostage by a closed dashboard tab."""

    def __init__(self, idle_seconds: int = 300):
        self.sessions: dict[int, RemoteSession] = {}
        self.idle_seconds = idle_seconds

    async def open(self, user_id: int, url: str, purpose: str = "", meta: dict | None = None) -> RemoteSession:
        rs = self.sessions.get(user_id)
        if rs is None:
            session = await BrowserSession(user_id, headless=True).__aenter__()
            page = await session.page("remote")
            rs = RemoteSession(user_id=user_id, session=session, page=page, purpose=purpose,
                               meta=meta or {})
            self.sessions[user_id] = rs
        rs.purpose = purpose or rs.purpose
        try:
            await rs.page.goto(url, wait_until="domcontentloaded")
        except Exception as e:
            log.warning("remote goto failed: %s", e)
        self._touch(rs)
        return rs

    def _touch(self, rs: RemoteSession) -> None:
        if rs.idle_task:
            rs.idle_task.cancel()
        rs.idle_task = asyncio.create_task(self._expire(rs.user_id))

    async def _expire(self, user_id: int) -> None:
        await asyncio.sleep(self.idle_seconds)
        rs = self.sessions.get(user_id)
        if rs and rs.clients == 0:
            await self.close(user_id)

    async def close_all(self) -> None:
        for uid in list(self.sessions):
            await self.close(uid)

    async def close(self, user_id: int) -> None:
        rs = self.sessions.pop(user_id, None)
        if not rs:
            return
        if rs.idle_task:
            rs.idle_task.cancel()
        try:
            await rs.session.__aexit__(None, None, None)
        except Exception as e:
            log.warning("remote close: %s", e)

    async def frame(self, rs: RemoteSession) -> str:
        jpg = await rs.page.screenshot(type="jpeg", quality=55)
        return base64.b64encode(jpg).decode()

    async def handle_event(self, rs: RemoteSession, ev: dict) -> None:
        self._touch(rs)
        t, p = ev.get("type"), rs.page
        try:
            if t == "click":
                await p.mouse.click(float(ev["x"]), float(ev["y"]),
                                    button=ev.get("button", "left"), click_count=int(ev.get("count", 1)))
            elif t == "move":
                await p.mouse.move(float(ev["x"]), float(ev["y"]))
            elif t == "type":
                await p.keyboard.type(str(ev.get("text", "")), delay=40)
            elif t == "key":
                await p.keyboard.press(str(ev["key"]))
            elif t == "scroll":
                await p.mouse.wheel(0, float(ev.get("dy", 0)))
            elif t == "navigate":
                await p.goto(str(ev["url"]), wait_until="domcontentloaded")
            elif t == "back":
                await p.go_back()
        except Exception as e:
            log.debug("remote event %s failed: %s", t, e)

    def current_url(self, rs: RemoteSession) -> str:
        try:
            return rs.page.url
        except Exception:
            return ""


hub = RemoteHub()
