from __future__ import annotations

from app.portals.base import PortalAdapter
from app.portals.indeed import Indeed
from app.portals.linkedin import LinkedIn
from app.portals.naukri import Naukri
from app.portals.shine import Shine
from app.portals.wellfound import Wellfound

ADAPTERS: dict[str, PortalAdapter] = {a.name: a for a in (LinkedIn(), Naukri(), Shine(), Indeed(), Wellfound())}
PORTAL_NAMES = list(ADAPTERS)


def adapters_for(db, user_id: int) -> dict[str, PortalAdapter]:
    """Built-in adapters plus the boards this user added on the Portals page."""
    from sqlalchemy import select

    from app.db.models import CustomPortal
    from app.portals.generic_portal import GenericPortal

    out = dict(ADAPTERS)
    for row in db.scalars(select(CustomPortal).where(CustomPortal.user_id == user_id, CustomPortal.enabled.is_(True))).all():
        out[row.name] = GenericPortal(row)
    return out


def get(name: str) -> PortalAdapter:
    return ADAPTERS[name]
