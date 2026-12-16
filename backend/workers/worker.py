"""
JARVIS Worker OS — Worker

A Worker owns a Claude session and a tool registry, and executes one workflow
step at a time as a small state machine. It reuses the existing ClaudeBrain tool
definitions/executor (brain.claude) and adds the cross-platform desktop tools
(tools.desktop), plus two synthetic control tools the model uses to signal
completion (`mark_step_done`) or to ask a human (`ask_human`).

The Worker is deliberately decoupled from FastAPI — it talks to the frontend
only through the event bus (events.bus).
"""

from __future__ import annotations

import json
import logging
import platform
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional

import anthropic

from config import cfg

_OS = platform.system()
from events import bus
from concurrency import run_tool
from db.database import session_scope
from db.models import Worker as WorkerRow, WorkflowRun, Credential
from credentials.vault import decrypt_credentials

# Reuse the existing Claude tool registry + executor without modifying it.
from brain.claude import TOOLS as BASE_TOOLS, _execute_tool as _execute_base_tool, _build_system_prompt
import estop
from tools import capture
from tools.desktop import DESKTOP_TOOLS, DESKTOP_TOOL_NAMES, execute_desktop_tool

log = logging.getLogger("jarvis.worker")


# ── Synthetic control tools (worker → engine signalling) ──────
CONTROL_TOOLS: list[dict] = [
    {
        "name": "mark_step_done",
        "description": "Call this when the current step is fully complete. Provide a short summary of what was accomplished.",
        "input_schema": {
            "type": "object",
            "properties": {"summary": {"type": "string", "description": "One-line summary of the outcome."}},
            "required": ["summary"],
        },
    },
    {
        "name": "ask_human",
        "description": (
            "Call this ONLY when you are genuinely blocked and need a human decision you cannot make "
            "autonomously (ambiguous choice, missing credential, unexpected screen). Provide a clear question."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"question": {"type": "string", "description": "The question for the human."}},
            "required": ["question"],
        },
    },
]

# The apprentice must drive the user's REAL, logged-in apps on the real screen —
# NOT a separate automated browser (which isn't logged in, flashes open/closed,
# and confuses everyone). So exclude the Playwright browser tools from skills.
_EXCLUDE_FROM_WORKER = {"browser_agent", "smart_browser_execute"}


def _dedupe_tools(tools: list[dict]) -> list[dict]:
    seen, out = set(), []
    for t in tools:
        if t["name"] in seen or t["name"] in _EXCLUDE_FROM_WORKER:
            continue
        seen.add(t["name"])
        out.append(t)
    return out


WORKER_TOOLS: list[dict] = _dedupe_tools(BASE_TOOLS + CONTROL_TOOLS)


@dataclass
class StepResult:
    success: bool
    summary: str = ""
    screenshot_b64: Optional[str] = None
    error_message: Optional[str] = None
    tool_calls_made: list[str] = field(default_factory=list)
    needs_human: bool = False


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


async def _route_tool(name: str, input_data: dict) -> str | dict:
    """Route a tool call to the desktop executor or the base ClaudeBrain executor."""
    if name in DESKTOP_TOOL_NAMES:
        return await execute_desktop_tool(name, input_data)
    return await _execute_base_tool(name, input_data)


class Worker:
    def __init__(self, worker_id: str):
        self.id = worker_id
        self.status = "idle"  # idle | running | paused | error
        self.client = anthropic.AsyncAnthropic(api_key=cfg.ANTHROPIC_API_KEY)
        self.model = cfg.CLAUDE_MODEL
        self.tools = WORKER_TOOLS
        self.max_iterations = 20  # cap runaway loops; GUI steps need several cycles each
        self._current_run_id: Optional[str] = None

    # ── Introspection ────────────────────────────────────────
    def _row(self) -> Optional[WorkerRow]:
        with session_scope() as s:
            return s.get(WorkerRow, self.id)

    def get_status(self) -> dict:
        return {"id": self.id, "status": self.status, "current_run_id": self._current_run_id}

    def _set_status(self, status: str, run_id: Optional[str] = None) -> None:
        self.status = status
        with session_scope() as s:
            row = s.get(WorkerRow, self.id)
            if row:
                row.status = status
                row.current_run_id = run_id
                s.add(row)
        bus.emit_soon({"type": "worker_status", "worker_id": self.id, "status": status, "run_id": run_id})

    # ── Credentials context ──────────────────────────────────
    def _credentials_hint(self) -> str:
        """List which app credentials this worker has (names only — never values)."""
        with session_scope() as s:
            rows = s.query(Credential).filter(Credential.worker_id == self.id).all()
            apps = [r.app_name for r in rows]
        if not apps:
            return ""
        return (
            "\nAVAILABLE CREDENTIALS (stored securely — request via get_credential when a login is needed): "
            + ", ".join(apps)
        )

    def _system_prompt(self, role_description: str) -> str:
        # Compact prompt (sent every iteration) — kept small to control token cost.
        try:
            from user_profile import get_profile_for_prompt
            prof = get_profile_for_prompt() or ""
        except Exception:
            prof = ""
        if len(prof) > 700:
            prof = prof[:700] + "…"

        return (
            f"You are {cfg.USERNAME}'s AI apprentice, running on {_OS}. You do ONE step of a task at a time.\n"
            f"JOB: {role_description[:300]}\n\n"
            "🔒 APPROVAL: never send, post, reply, delete, or do anything irreversible without calling "
            "request_approval first and getting approval. Reading, drafting and opening are fine.\n"
            "🚫 NEVER post or send messages to Microsoft Teams (or any chat) automatically, in any skill. "
            "Only DRAFT and SAVE updates; the user posts them manually.\n"
            "🔎 ASK FIRST: At the very START of a run — before any real work — call ask_human to get the specifics for "
            "THIS run (which meeting/person/topic/recipient, scope, constraints, tone). Wait for the answer, then proceed. "
            "Only skip if every needed detail is already provided.\n\n"
            "EFFICIENCY (important — saves cost and is more reliable):\n"
            "- Prefer LOCAL/TEXT tools: read_emails (text), read_file, list_directory, web_search. "
            "Do NOT open a browser or take screenshots for anything you can get as text.\n"
            "- Only use get_screen_state when a GUI is truly unavoidable, and take as FEW screenshots as possible.\n"
            "- For review / triage / status tasks: just read & summarize. Do NOT open tabs or click around.\n\n"
            "FOR NATIVE DESKTOP APPS (Teams, Outlook, Figma, Claude desktop): prefer UI Automation. START by calling "
            "ui_focus(window='<app>') to bring it to the front and CONFIRM it's foregrounded — some apps (like the "
            "Claude desktop app) auto-hide the moment they lose focus, so this is what keeps them visible while you "
            "work. Then ui_inspect to see the controls, then ui_click / ui_type BY NAME. It's reliable and costs no "
            "vision tokens. Use screenshots only if UI Automation can't find the control. IMPORTANT: if you need to "
            "call ask_human, do it BEFORE ui_focus — the question pulls focus back to JARVIS and would hide the app.\n"
            "IF A GUI IS UNAVOIDABLE (or web pages): call get_screen_state, then click a point you can SEE in that image "
            "(coordinates are image pixels). Never guess coordinates or repeat a failed click; after 2 failures, "
            "call ask_human. NEVER assume an app is open — read the screenshot.\n"
            "BEFORE opening any app/URL: get_screen_state FIRST. If the target is ALREADY open in a browser tab or "
            "window, SWITCH to it (click its tab) instead of opening a new one. NEVER close the user's tabs or windows "
            "(no Alt+F4, no Ctrl+W, no clicking the ✕). Just read what's on screen.\n\n"
            "When you SAVE notes/summaries with create_note, write clean Markdown: a top '# Title' heading, "
            "short sections with **bold** labels, and bullet points — never a wall of text.\n"
            "When the step is done, call mark_step_done with a short summary (it is passed to the next step).\n"
            "🆘 IF YOU GET STUCK — do NOT silently retry or give up. After ~2 failed attempts at the same action, or "
            "on an unexpected screen / login wall / missing detail, call ask_human with a clear explanation: what you "
            "were doing, how far you got, what went wrong, and exactly what you need to continue. This pauses the run "
            "and brings JARVIS to the front so the user can help.\n"
            + self._credentials_hint()
            + (f"\nABOUT THE USER:\n{prof}" if prof.strip() else "")
        )

    # ── Run log persistence ──────────────────────────────────
    def _append_log(self, run_id: str, message: str, level: str = "info", step_index: int = -1) -> None:
        entry = {"ts": _utcnow().isoformat(), "level": level, "message": message, "step_index": step_index}
        with session_scope() as s:
            run = s.get(WorkflowRun, run_id)
            if run:
                try:
                    entries = json.loads(run.log)
                except Exception:
                    entries = []
                entries.append(entry)
                run.log = json.dumps(entries)
                s.add(run)
        bus.emit_soon({"type": "run_log", "run_id": run_id, "entry": entry})

    # ── Ambiguity handling ───────────────────────────────────
    async def handle_ambiguity(self, question: str, run_id: str, screenshot_b64: Optional[str]) -> str:
        """Pause the run, ask the user via the event bus, and await their response."""
        self._set_status("paused", run_id)
        with session_scope() as s:
            run = s.get(WorkflowRun, run_id)
            worker_row = s.get(WorkerRow, self.id)
            worker_name = worker_row.name if worker_row else "Worker"
            if run:
                run.status = "paused"
                s.add(run)
        self._append_log(run_id, f"Needs human input: {question}", level="warn")
        await bus.emit(
            {
                "type": "ambiguity",
                "run_id": run_id,
                "worker_id": self.id,
                "worker_name": worker_name,
                "question": question,
                "screenshot_b64": screenshot_b64,
            }
        )
        response = await bus.wait_for_human(run_id)
        self._set_status("running", run_id)
        with session_scope() as s:
            run = s.get(WorkflowRun, run_id)
            wf_id = run.workflow_id if run else None
            if run:
                run.status = "running"
                s.add(run)
        self._append_log(run_id, f"Human responded: {response}")

        # LEARN: remember how the user got us unstuck so we don't get stuck here again.
        try:
            if response and "no response provided" not in response:
                from playbook import add_lesson
                add_lesson(question, response, source="ask_human", skill_id=wf_id)
        except Exception:
            pass

        return response or "(no response provided — use your best judgement)"

    # ── Step execution ───────────────────────────────────────
    async def execute_step(self, step: dict, run_id: str, step_index: int,
                           role_description: str = "", prior_context: str = "",
                           workflow_id: Optional[str] = None) -> StepResult:
        self._current_run_id = run_id
        title = step.get("title", f"Step {step_index + 1}")
        description = step.get("description", title)
        expected = step.get("expected_outcome", "")

        system = self._system_prompt(role_description)

        # Inject any lessons relevant to THIS step (learned from earlier stuck moments
        # or Shadow Mode). Only a few pertinent ones are pulled — context stays lean.
        try:
            from playbook import relevant_block
            block = relevant_block(f"{title} {description} {expected} {role_description}",
                                   skill_id=workflow_id, username=cfg.USERNAME)
            if block:
                system = system + "\n\n" + block
        except Exception:
            pass
        messages: list[dict] = [
            {
                "role": "user",
                "content": (
                    f"You are executing a multi-step task, one step at a time.\n"
                    + (f"\nRESULTS FROM EARLIER STEPS (use these — do not redo them):\n{prior_context}\n\n"
                       if prior_context else "")
                    + f"CURRENT STEP: {title}\n"
                    f"WHAT TO DO: {description}\n"
                    + (f"EXPECTED OUTCOME: {expected}\n" if expected else "")
                    + "Begin now. Call mark_step_done with a summary when finished — that summary is passed to the next step."
                ),
            }
        ]

        tool_calls_made: list[str] = []
        last_screenshot: Optional[str] = None
        estop_gen = estop.generation()

        for _ in range(self.max_iterations):
            if estop.stopped_since(estop_gen):
                return StepResult(False, error_message=estop.STOPPED_MSG, screenshot_b64=last_screenshot,
                                  tool_calls_made=tool_calls_made)
            _trim_old_images(messages)  # keep only the most recent screenshot to save tokens
            try:
                response = await self.client.messages.create(
                    model=self.model,
                    max_tokens=cfg.CLAUDE_MAX_TOKENS,
                    system=system,
                    tools=self.tools,
                    messages=messages,
                )
            except Exception as e:
                log.error(f"Worker {self.id} model error: {e}")
                return StepResult(False, error_message=str(e), screenshot_b64=last_screenshot,
                                  tool_calls_made=tool_calls_made)

            text_parts: list[str] = []
            tool_uses: list[Any] = []
            for block in response.content:
                if block.type == "text":
                    text_parts.append(block.text)
                elif block.type == "tool_use":
                    tool_uses.append(block)

            text_summary = "".join(text_parts).strip()

            # No tools requested → treat as step complete
            if not tool_uses:
                return StepResult(True, summary=text_summary or "Step complete.",
                                  screenshot_b64=last_screenshot, tool_calls_made=tool_calls_made)

            messages.append({"role": "assistant", "content": response.content})
            tool_results: list[dict] = []

            for tu in tool_uses:
                name, tin = tu.name, tu.input
                tool_calls_made.append(name)

                # ── control tools ──
                if name == "mark_step_done":
                    summary = tin.get("summary", text_summary or "Step complete.")
                    self._append_log(run_id, f"Step done: {summary}", step_index=step_index)
                    return StepResult(True, summary=summary, screenshot_b64=last_screenshot,
                                      tool_calls_made=tool_calls_made)

                if name == "ask_human":
                    answer = await self.handle_ambiguity(tin.get("question", "I need guidance."),
                                                         run_id, last_screenshot)
                    tool_results.append({"type": "tool_result", "tool_use_id": tu.id,
                                         "content": [{"type": "text", "text": answer}]})
                    continue

                # ── real tools ──
                if estop.stopped_since(estop_gen):
                    return StepResult(False, error_message=estop.STOPPED_MSG, screenshot_b64=last_screenshot,
                                      tool_calls_made=tool_calls_made)
                await bus.emit({"type": "tool_call", "run_id": run_id, "step_index": step_index,
                                "tool": name, "input": _safe(tin)})
                self._append_log(run_id, f"→ {name}({_short(_safe(tin))})", step_index=step_index)

                # Share the process-wide desktop lock with the chat brain and any
                # other workers, so only one task drives the physical screen at a time.
                result = await run_tool(name, lambda: _route_tool(name, tin))

                screenshot_b64 = None
                if isinstance(result, dict) and "screenshot_b64" in result:
                    screenshot_b64 = result["screenshot_b64"]
                    last_screenshot = screenshot_b64
                    result_str = result.get("text", "OK")
                else:
                    result_str = result if isinstance(result, str) else json.dumps(result, default=str)

                await bus.emit({"type": "tool_result", "run_id": run_id, "step_index": step_index,
                                "tool": name, "summary": _short(result_str),
                                "screenshot_b64": screenshot_b64})

                content: list[dict] = [{"type": "text", "text": result_str}]
                if screenshot_b64:
                    content.append({"type": "image", "source": {"type": "base64",
                                    "media_type": capture.media_type(screenshot_b64), "data": screenshot_b64}})
                tool_results.append({"type": "tool_result", "tool_use_id": tu.id, "content": content})

            messages.append({"role": "user", "content": tool_results})

        # Ran out of iterations
        return StepResult(False, error_message="Step exceeded max iterations without completing.",
                          screenshot_b64=last_screenshot, tool_calls_made=tool_calls_made)


def _safe(d: Any) -> Any:
    """Redact obviously sensitive fields before emitting to the UI/log."""
    if isinstance(d, dict):
        return {k: ("••••" if k.lower() in ("password", "secret", "token", "api_key") else v)
                for k, v in d.items()}
    return d


def _short(x: Any, n: int = 160) -> str:
    s = x if isinstance(x, str) else json.dumps(x, default=str)
    return s if len(s) <= n else s[:n] + "…"


def _trim_old_images(messages: list[dict]) -> None:
    """Replace all but the most recent screenshot with a placeholder.

    Claude bills images by pixel area, and every iteration otherwise resends the
    entire history of screenshots. Keeping only the latest keeps token use flat.
    """
    # Find the last message index that carries an image.
    last_img_idx = -1
    for i, m in enumerate(messages):
        content = m.get("content")
        if isinstance(content, list):
            for block in content:
                if isinstance(block, dict) and block.get("type") == "tool_result":
                    if any(isinstance(x, dict) and x.get("type") == "image"
                           for x in block.get("content", [])):
                        last_img_idx = i

    for i, m in enumerate(messages):
        if i == last_img_idx:
            continue
        content = m.get("content")
        if not isinstance(content, list):
            continue
        for block in content:
            if isinstance(block, dict) and block.get("type") == "tool_result":
                new_content = []
                for x in block.get("content", []):
                    if isinstance(x, dict) and x.get("type") == "image":
                        new_content.append({"type": "text", "text": "[earlier screenshot omitted to save tokens]"})
                    else:
                        new_content.append(x)
                block["content"] = new_content
