"""One persistent Chromium profile per user. Portal logins live in that profile, so a
one-time interactive login keeps working across unattended runs until the portal
expires the cookie.

Only one context is active per worker at a time (`BROWSER_LOCK`): the browser is the
scarce resource here, and running two users' sessions side by side doubles the memory
and halves the believability of the pacing."""

from __future__ import annotations

import asyncio
import logging
import os
import signal
import subprocess
from pathlib import Path

from playwright.async_api import BrowserContext, Page, Playwright, async_playwright

from app.config import settings

log = logging.getLogger(__name__)
BROWSER_LOCK = asyncio.Lock()
VIEWPORT = {"width": 1280, "height": 860}
# The bundled headless shell announces itself as "HeadlessChrome" and lacks the features
# edge WAFs fingerprint; Naukri's Akamai returned Access Denied to it (verified 2026-12-12).
# The full Chromium build (channel="chromium") with a UA that drops "Headless" passes.
UA_TEMPLATE = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
               "Chrome/{major}.0.0.0 Safari/537.36")


def profile_pids(profile_dir: Path) -> list[int]:
    """Chromium processes that were launched with this profile directory."""
    try:
        out = subprocess.run(["pgrep", "-f", f"--user-data-dir={profile_dir}"], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    return [int(x) for x in out.split() if x.strip().isdigit() and int(x) != os.getpid()]


def reclaim_profile(profile_dir: Path) -> int:
    """Only this app ever opens the profile, so anything still holding it is a leak from a
    previous session (a close that failed, a crashed run). Kill it and clear the lock
    files so the next launch does not fail with 'ProcessSingleton'."""
    pids = profile_pids(profile_dir)
    for sig in (signal.SIGTERM, signal.SIGKILL):
        for pid in pids:
            try:
                os.kill(pid, sig)
            except ProcessLookupError:
                pass
            except OSError as e:
                log.warning("reclaim: could not signal %s: %s", pid, e)
        if pids:
            import time
            time.sleep(1.0)
            pids = profile_pids(profile_dir)
        if not pids:
            break
    for name in ("SingletonLock", "SingletonSocket", "SingletonCookie"):
        try:
            (profile_dir / name).unlink()
        except FileNotFoundError:
            pass
        except OSError as e:
            log.warning("reclaim: could not remove %s: %s", name, e)
    return len(pids)


def _ua_cache() -> Path:
    return settings.data_dir / "chromium-major.txt"


def _ua(major: str = "") -> str:
    if not major:
        try:
            major = _ua_cache().read_text().strip()
        except OSError:
            major = "160"
    return UA_TEMPLATE.format(major=major)


class BrowserSession:
    def __init__(self, user_id: int, headless: bool | None = None):
        self.user_id = user_id
        self.headless = settings.headless if headless is None else headless
        self.profile_dir: Path = settings.user_dir(user_id) / "browser"
        self._pw: Playwright | None = None
        self.context: BrowserContext | None = None
        self._pages: dict[str, Page] = {}

    async def __aenter__(self) -> "BrowserSession":
        await BROWSER_LOCK.acquire()
        try:
            self._pw = await async_playwright().start()
            kwargs = dict(user_data_dir=str(self.profile_dir), headless=self.headless,
                          viewport=VIEWPORT, user_agent=_ua(), locale="en-IN",
                          timezone_id="Asia/Kolkata", slow_mo=settings.slow_mo_ms,
                          args=["--disable-blink-features=AutomationControlled"],
                          ignore_default_args=["--enable-automation"])
            if settings.browser_channel:
                kwargs["channel"] = settings.browser_channel
            try:
                self.context = await self._pw.chromium.launch_persistent_context(**kwargs)
            except Exception as e:
                if "ProcessSingleton" not in str(e) and "already in use" not in str(e):
                    raise
                # A leaked browser from an earlier session still holds the profile: take it back once.
                left = await asyncio.to_thread(reclaim_profile, self.profile_dir)
                log.warning("browser profile for user %s was locked by a leaked process; reclaimed (%s still alive)", self.user_id, left)
                self.context = await self._pw.chromium.launch_persistent_context(**kwargs)
            # Keep the advertised Chrome major in step with the real engine; a mismatch
            # is itself a fingerprint. Relaunch once if the cached guess was stale.
            real_major = (self.context.browser.version if self.context.browser else "").split(".")[0]
            if real_major and real_major not in kwargs["user_agent"]:
                try:
                    _ua_cache().write_text(real_major)
                except OSError:
                    pass
                await self.context.close()
                kwargs["user_agent"] = _ua(real_major)
                self.context = await self._pw.chromium.launch_persistent_context(**kwargs)
            self.context.set_default_timeout(20_000)
            # Hide the most common automation tell.
            await self.context.add_init_script(
                "Object.defineProperty(navigator, 'webdriver', {get: () => undefined});")
        except Exception:
            BROWSER_LOCK.release()
            raise
        return self

    async def __aexit__(self, *exc) -> None:
        """Close hard. A close that hangs or raises must not leave Chromium holding the profile."""
        try:
            try:
                if self.context:
                    await asyncio.wait_for(self.context.close(), timeout=15)
            except Exception as e:
                log.warning("browser context close failed (%s); killing the profile's processes", e)
            try:
                if self._pw:
                    await asyncio.wait_for(self._pw.stop(), timeout=10)
            except Exception as e:
                log.warning("playwright stop failed: %s", e)
            if profile_pids(self.profile_dir):
                await asyncio.to_thread(reclaim_profile, self.profile_dir)
        finally:
            BROWSER_LOCK.release()

    async def page(self, name: str = "main") -> Page:
        p = self._pages.get(name)
        if p is None or p.is_closed():
            p = await self.context.new_page()
            self._pages[name] = p
        return p

    async def screenshot(self, page: Page, path: Path) -> str:
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            await page.screenshot(path=str(path), full_page=False)
        except Exception as e:  # evidence is best-effort; never fail the step over it
            log.warning("screenshot failed: %s", e)
            return ""
        return str(path)
