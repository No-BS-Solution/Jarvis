"""
JARVIS — Fleet API

Read-only snapshot of the background-agent fleet, so the desktop UI can render
its "agents running" indicator on load / reconnect. Live changes also arrive over
the WebSocket as `fleet_update`; this endpoint is the initial-state source.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter

log = logging.getLogger("jarvis.api.fleet")
router = APIRouter(tags=["fleet"])


@router.get("/fleet")
async def get_fleet_status():
    from fleet import get_fleet
    f = get_fleet()
    return {"agents": f.status(), "running": f.running_count(), "max": f.max_concurrent}


@router.post("/fleet/{agent_id}/cancel")
async def cancel_agent(agent_id: str):
    from fleet import get_fleet
    ok = get_fleet().cancel(agent_id)
    return {"ok": ok}
