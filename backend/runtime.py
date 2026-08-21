"""
JARVIS Worker OS — Runtime references

Holds process-wide singletons that are created at server startup (currently the
scheduler) so API routers can reach them without importing main.py (avoiding a
circular import). The registry is already a singleton via WorkerRegistry.get().
"""

from __future__ import annotations

from typing import Optional

_scheduler: Optional["object"] = None


def set_scheduler(scheduler) -> None:
    global _scheduler
    _scheduler = scheduler


def get_scheduler():
    return _scheduler
