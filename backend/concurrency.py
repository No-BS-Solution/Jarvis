"""
JARVIS — Concurrency primitives (the "do multiple things at once" engine)

The physical desktop is a single resource: there is ONE mouse, ONE keyboard,
ONE screen and ONE foreground window. Two tasks can never drive it at the same
time — they'd fight over the cursor and focus. So JARVIS runs on two lanes:

  • DESKTOP lane  — anything that clicks/types/focuses/opens a window or drives a
                    real browser. Guarded by a single process-wide lock so only
                    ONE such action runs at a time (shared across the chat brain
                    AND the background workers — one physical desktop).

  • API/text lane — read_emails, web_search, calendar, file reads, MCP tools, …
                    Pure API/text, no screen. These run in PARALLEL, capped by a
                    semaphore so we don't hammer external services.

`run_tool` wraps a single tool coroutine on the correct lane. Callers decide
per-tool which lane to use via `is_exclusive`.
"""

from __future__ import annotations

import asyncio
from typing import Awaitable, Callable, TypeVar

from tools.desktop import DESKTOP_TOOL_NAMES

T = TypeVar("T")

# How many API/text tool calls may run concurrently.
API_CONCURRENCY = 4

# asyncio primitives are bound to the event loop that first uses them. In
# production there's a single long-lived loop, but tests (and any loop restart)
# create new loops — so we lazily create ONE lock + semaphore PER loop. Within a
# given loop this still means a single desktop lock shared by the chat brain and
# every worker (one physical screen).
_per_loop: "dict[Any, tuple[asyncio.Lock, asyncio.Semaphore]]" = {}


def _lane_primitives() -> tuple[asyncio.Lock, asyncio.Semaphore]:
    loop = asyncio.get_event_loop()
    prim = _per_loop.get(loop)
    if prim is None:
        prim = (asyncio.Lock(), asyncio.Semaphore(API_CONCURRENCY))
        _per_loop[loop] = prim
    return prim

# Tools that must never overlap another desktop action. This is the low-level
# control set plus every higher-level tool that clicks / types / changes focus /
# opens a window / drives a real browser. Read-only inspection (ui_inspect,
# get_active_window_title) is intentionally left OFF this list so it can run in
# parallel. Approval-gated / sensitive tools are serialized too, so we never fire
# two blocking approval prompts at once.
EXCLUSIVE_TOOLS: set[str] = set(DESKTOP_TOOL_NAMES) | {
    # window / focus / launch
    "open_application", "control_app", "ui_focus",
    # keyboard / mouse
    "type_text", "press_key", "smart_click", "ui_click", "ui_type",
    "human_scroll", "human_right_click", "watch_for",
    # real, visible browser automation
    "browser_agent", "smart_browser_execute", "read_webmail", "open_email",
    # blocking / irreversible → serialize so approval prompts don't collide
    "request_approval", "send_telegram_message", "run_terminal_command",
    "file_operation",
}


def is_exclusive(tool_name: str) -> bool:
    """True if the tool must run alone on the desktop lane."""
    return tool_name in EXCLUSIVE_TOOLS


async def run_tool(tool_name: str, coro_factory: Callable[[], Awaitable[T]]) -> T:
    """
    Run one tool coroutine on the lane appropriate to `tool_name`.

    `coro_factory` is a zero-arg callable returning the awaitable, so the
    coroutine is only created once we hold the lane (avoids "coroutine was never
    awaited" warnings if we ever short-circuit).
    """
    desktop_lock, api_semaphore = _lane_primitives()
    if is_exclusive(tool_name):
        async with desktop_lock:
            return await coro_factory()
    async with api_semaphore:
        return await coro_factory()
