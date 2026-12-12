from __future__ import annotations

from app.portals.base import PortalAdapter
from app.portals.indeed import Indeed
from app.portals.linkedin import LinkedIn
from app.portals.naukri import Naukri
from app.portals.shine import Shine
from app.portals.wellfound import Wellfound

ADAPTERS: dict[str, PortalAdapter] = {a.name: a for a in (LinkedIn(), Naukri(), Shine(), Indeed(), Wellfound())}
PORTAL_NAMES = list(ADAPTERS)


def get(name: str) -> PortalAdapter:
    return ADAPTERS[name]
