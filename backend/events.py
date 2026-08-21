"""
JARVIS Worker OS — Event Bus

A tiny in-process pub/sub used to fan worker/run events out to:
  1. All connected WebSocket clients (the desktop dashboard) — via subscribers
  2. Per-run SSE streams — via per-run asyncio.Queues
  3. The ambiguity gate — a per-run Event a worker awaits when it needs a human

There is one module-level singleton `bus`. It carries no heavy state and is
safe to import from anywhere (workers, engine, api, main) without cycles.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Awaitable, Callable

log = logging.getLogger("jarvis.events")

WsSubscriber = Callable[[dict], Awaitable[None]]


class _AmbiguityGate:
    __slots__ = ("event", "response")

    def __init__(self) -> None:
        self.event = asyncio.Event()
        self.response: str | None = None


class EventBus:
    def __init__(self) -> None:
        self._ws_subscribers: list[WsSubscriber] = []
        self._run_queues: dict[str, set[asyncio.Queue]] = {}
        self._gates: dict[str, _AmbiguityGate] = {}
        self._approvals: dict[str, _AmbiguityGate] = {}

    # ── WebSocket fan-out ────────────────────────────────────
    def subscribe_ws(self, cb: WsSubscriber) -> None:
        self._ws_subscribers.append(cb)

    async def emit(self, event: dict) -> None:
        """Broadcast an event to all WS subscribers and any per-run SSE queues."""
        for cb in list(self._ws_subscribers):
            try:
                await cb(event)
            except Exception as e:  # pragma: no cover
                log.debug(f"ws subscriber error: {e}")

        run_id = event.get("run_id")
        if run_id and run_id in self._run_queues:
            for q in list(self._run_queues[run_id]):
                try:
                    q.put_nowait(event)
                except Exception:
                    pass

    def emit_soon(self, event: dict) -> None:
        """Fire-and-forget emit from sync code — schedules on the running loop."""
        try:
            loop = asyncio.get_running_loop()
            loop.create_task(self.emit(event))
        except RuntimeError:
            pass  # no loop running; drop

    # ── Per-run SSE streams ──────────────────────────────────
    def open_run_stream(self, run_id: str) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue()
        self._run_queues.setdefault(run_id, set()).add(q)
        return q

    def close_run_stream(self, run_id: str, q: asyncio.Queue) -> None:
        queues = self._run_queues.get(run_id)
        if queues:
            queues.discard(q)
            if not queues:
                self._run_queues.pop(run_id, None)

    # ── Ambiguity gate (worker ⇄ human) ──────────────────────
    def create_gate(self, run_id: str) -> _AmbiguityGate:
        gate = _AmbiguityGate()
        self._gates[run_id] = gate
        return gate

    async def wait_for_human(self, run_id: str, timeout: float | None = None) -> str:
        """Block until a human resolves the ambiguity for this run."""
        gate = self._gates.get(run_id) or self.create_gate(run_id)
        if timeout:
            await asyncio.wait_for(gate.event.wait(), timeout=timeout)
        else:
            await gate.event.wait()
        response = gate.response or ""
        self._gates.pop(run_id, None)
        return response

    def resolve_human(self, run_id: str, response: str) -> bool:
        """Called by the API when the user answers an ambiguity prompt."""
        gate = self._gates.get(run_id)
        if not gate:
            return False
        gate.response = response
        gate.event.set()
        return True

    # ── Approval gate (nothing irreversible without a human OK) ──
    def create_approval(self, approval_id: str) -> _AmbiguityGate:
        gate = _AmbiguityGate()
        self._approvals[approval_id] = gate
        return gate

    async def wait_for_approval(self, approval_id: str, timeout: float = 300.0) -> bool:
        """Block until the user approves/denies. Returns True if approved.

        On timeout, denies by default (fail-safe)."""
        gate = self._approvals.get(approval_id) or self.create_approval(approval_id)
        try:
            await asyncio.wait_for(gate.event.wait(), timeout=timeout)
        except asyncio.TimeoutError:
            self._approvals.pop(approval_id, None)
            return False
        approved = gate.response == "approved"
        self._approvals.pop(approval_id, None)
        return approved

    def resolve_approval(self, approval_id: str, approved: bool) -> bool:
        gate = self._approvals.get(approval_id)
        if not gate:
            return False
        gate.response = "approved" if approved else "denied"
        gate.event.set()
        return True


# Module-level singleton
bus = EventBus()
