"""
JARVIS — Agent fleet (run multiple autonomous agents at once)

The chat brain can dispatch a task to a BACKGROUND agent instead of doing it
inline. Each background agent is a full autonomous brain loop (cheap model, all
tools, approval gates intact) running as its own asyncio task. Several run
concurrently: their API/research/file work overlaps in parallel, while any
desktop-GUI actions serialize behind the shared per-target desktop lock (one
physical screen — see concurrency.py). When an agent finishes, its result is
delivered to Telegram + the desktop chat.

This is JARVIS "doing multiple things at once": you can hand it three errands and
it works them in parallel, reporting each as it lands, while the main chat stays
free for you.

Safety: approval-gated actions (send/post/delete/pay) still block on the normal
approval queue even from a background agent, so nothing sensitive fires
unattended. A concurrency cap (JARVIS_MAX_AGENTS, default 4) bounds the blast
radius and cost.
"""

from __future__ import annotations

import asyncio
import logging
import os
import time

log = logging.getLogger("jarvis.fleet")


class FleetManager:
    """Singleton that spawns and tracks concurrent background agents."""

    _instance: "FleetManager | None" = None

    def __init__(self):
        # id -> {task, desc, status, started, finished, result, cost}
        self.agents: dict[str, dict] = {}
        self._deliver = None            # async fn(text) injected by main.py
        self._on_change = None          # async fn(status_list) — UI live updates
        self._counter = 0
        self.brain_factory = None       # override in tests; else ClaudeBrain
        self.max_concurrent = int(os.getenv("JARVIS_MAX_AGENTS", "4"))

    @classmethod
    def get(cls) -> "FleetManager":
        if cls._instance is None:
            cls._instance = FleetManager()
        return cls._instance

    def set_deliver(self, fn) -> None:
        """Register the async delivery callback (Telegram + desktop broadcast)."""
        self._deliver = fn

    def set_on_change(self, fn) -> None:
        """Register an async callback fired (with the status list) whenever the
        roster changes — used to push live updates to the desktop UI."""
        self._on_change = fn

    def _emit_change(self) -> None:
        if self._on_change is None:
            return
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                asyncio.ensure_future(self._on_change(self.status()))
        except Exception:  # pragma: no cover
            pass

    # ── lifecycle ──────────────────────────────────────────────────────────

    def running_count(self) -> int:
        return sum(1 for a in self.agents.values() if a["status"] == "running")

    def _make_brain(self):
        if self.brain_factory is not None:
            return self.brain_factory()
        from brain.claude import ClaudeBrain
        return ClaudeBrain()

    def spawn(self, task_text: str) -> "str | None":
        """Launch a background agent for `task_text`. Returns its id, or None if
        the fleet is at capacity."""
        task_text = (task_text or "").strip()
        if not task_text:
            return None
        if self.running_count() >= self.max_concurrent:
            return None
        self._counter += 1
        agent_id = f"agent-{self._counter}"
        self.agents[agent_id] = {
            "task": asyncio.ensure_future(self._run(agent_id, task_text)),
            "desc": task_text,
            "status": "running",
            "started": time.time(),
            "finished": None,
            "result": "",
            "cost": 0.0,
        }
        log.info(f"🤖 Fleet: spawned {agent_id} — {task_text[:80]}")
        self._emit_change()
        return agent_id

    async def _run(self, agent_id: str, task_text: str) -> None:
        rec = self.agents[agent_id]
        brain = self._make_brain()
        full, cost = "", 0.0
        try:
            async for ev in brain.chat(
                [{"role": "user", "content": task_text}], source="background"
            ):
                etype = ev.get("type")
                if etype == "text_delta":
                    full += ev.get("text", "")
                elif etype == "text_done":
                    full = ev.get("text", full)
                elif etype == "usage":
                    cost = ev.get("cost_usd", cost)
            rec["status"] = "done"
            rec["result"] = (full or "").strip()
            rec["cost"] = cost
            summary = rec["result"][:1500] or "(no textual result)"
            await self._notify(
                f"✅ Background {agent_id} finished — {rec['desc'][:60]}\n\n{summary}"
            )
        except asyncio.CancelledError:
            rec["status"] = "cancelled"
            raise
        except Exception as e:  # keep the fleet alive no matter what one agent does
            rec["status"] = "error"
            rec["result"] = str(e)
            log.warning(f"Fleet {agent_id} failed: {e}")
            await self._notify(f"⚠️ Background {agent_id} failed — {rec['desc'][:60]}\n{e}")
        finally:
            rec["finished"] = time.time()
            self._emit_change()

    async def _notify(self, text: str) -> None:
        if self._deliver is None:
            return
        try:
            await self._deliver(text)
        except Exception as e:  # pragma: no cover
            log.warning(f"Fleet delivery failed: {e}")

    def cancel(self, agent_id: str) -> bool:
        rec = self.agents.get(agent_id)
        if not rec or rec["status"] != "running":
            return False
        rec["task"].cancel()
        self._emit_change()
        return True

    # ── introspection ──────────────────────────────────────────────────────

    def status(self) -> list[dict]:
        out = []
        for aid, a in self.agents.items():
            elapsed = int((a["finished"] or time.time()) - a["started"])
            out.append({
                "id": aid,
                "status": a["status"],
                "task": a["desc"][:80],
                "elapsed_s": elapsed,
                "cost_usd": round(a["cost"], 4),
                "result": a["result"][:400] if a["status"] != "running" else "",
            })
        return out

    def status_text(self) -> str:
        rows = self.status()
        if not rows:
            return "No background agents have run yet."
        icons = {"running": "⏳", "done": "✅", "error": "⚠️", "cancelled": "🚫"}
        lines = [f"Background agents ({self.running_count()} running):"]
        for r in rows:
            line = f"  {icons.get(r['status'], '•')} {r['id']} [{r['status']}] {r['task']} ({r['elapsed_s']}s"
            if r["cost_usd"]:
                line += f", ${r['cost_usd']:.4f}"
            line += ")"
            lines.append(line)
            if r["result"]:
                lines.append(f"      ↳ {r['result'][:200]}")
        return "\n".join(lines)


def get_fleet() -> FleetManager:
    return FleetManager.get()
