"""Pacing. Portals ban accounts that click like a script; this is the only thing that
stands between a run and a restricted LinkedIn, so every adapter goes through it."""

from __future__ import annotations

import asyncio
import random


async def pause(lo: float = 0.8, hi: float = 2.4) -> None:
    await asyncio.sleep(random.uniform(lo, hi))


async def long_pause() -> None:
    """Between applications. Several seconds, occasionally much longer."""
    await asyncio.sleep(random.uniform(6, 14) + (random.uniform(15, 40) if random.random() < 0.15 else 0))


async def type_text(locator, text: str) -> None:
    """Type with a human cadence for short values; paste long ones (a recruiter form
    with a 600-char answer typed at 60ms a key is itself suspicious)."""
    await locator.click()
    await locator.fill("")
    if len(text) <= 60:
        await locator.press_sequentially(text, delay=random.randint(35, 110))
    else:
        await locator.fill(text)
    await pause(0.2, 0.6)
