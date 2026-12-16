"""
JARVIS — Claude Brain

Drop-in replacement for gemini.py.
Same interface: ClaudeBrain.chat() yields the same event dicts.
"""

from __future__ import annotations

import asyncio
import json
import logging
import platform
import re
import subprocess
import time
import uuid
import webbrowser
from contextvars import ContextVar
from typing import Any, AsyncGenerator

import anthropic

import estop
import routines
from config import cfg
from events import bus
from concurrency import run_tool
from brain import router
from brain.harness import ToolGuard, classify_error
from tools import capture
from tools import desktop
from tools.desktop import DESKTOP_TOOLS, DESKTOP_TOOL_NAMES, execute_desktop_tool

_OS = platform.system()  # 'Windows' | 'Darwin' | 'Linux'

# Tools that can send, delete, or otherwise do something irreversible. These are
# HARD-GATED: they cannot run until the user approves in the UI.
SENSITIVE_TOOLS = {"send_telegram_message", "run_terminal_command"}

# Plain desktop actions whose follow-up step is simple enough for the cheap
# gui_step model. ui_inspect is left out on purpose: reading a control list and
# deciding what it means goes back to the main model.
GUI_STEP_TOOLS = {
    "click", "type_text", "hotkey", "scroll", "get_screen_state", "take_screenshot",
    "press_key", "wait_seconds", "ui_focus", "ui_click", "ui_type", "open_application",
    "list_windows", "human_scroll", "human_right_click", "smart_click",
    "open_url", "play_youtube",
}


# Clicking a control with one of these names is irreversible/outward-facing, so it
# is hard-gated behind approval (the prompt asks the model to request it; this
# makes sure). Pixel clicks and keyboard shortcuts carry no name and can't be checked.
_RISKY_CLICK = re.compile(
    r"\b(send|submit|buy|purchase|place order|checkout|check out|pay|delete|post|publish)\b", re.I)

# Approvals the user granted in this chat turn and not yet used by a gated click.
# None outside a chat turn (workers) → every risky click asks.
_turn_approvals: ContextVar[dict | None] = ContextVar("jarvis_turn_approvals", default=None)


async def _gate_risky_click(label: str) -> str | None:
    """Return a refusal string if a risky named click is not approved, else None."""
    if not _RISKY_CLICK.search(label or ""):
        return None
    state = _turn_approvals.get()
    if state and state.get("granted", 0) > 0:
        state["granted"] -= 1  # one approval covers one irreversible click
        return None
    if await _request_approval(f"Click '{label}'", f"JARVIS wants to click '{label}'. This may send, buy, "
                               f"post or delete something and can't be undone."):
        return None
    return f"DENIED — the user did not approve clicking '{label}'. Do NOT try another way to do it."


def _pick_step_model(base: str, prev_batch_gui: bool, escalated: bool) -> str:
    """Model for the next loop iteration: escalated -> agentic for the rest of the
    turn; right after a pure-GUI batch -> the cheap gui_step model; else the turn's model."""
    if escalated:
        return router.pick("agentic")
    if cfg.GUI_FAST_LOOP and prev_batch_gui:
        return router.pick("gui_step")
    return base
from preferences import get_preferences_for_prompt, get_preferences
from user_profile import (
    get_profile_for_prompt,
    learn_fact,
    add_contact,
    add_email_account,
)

log = logging.getLogger("jarvis.brain")


# ── Tool Definitions (Anthropic format) ───────────────────────
TOOLS: list[dict] = [
    {
        "name": "take_screenshot",
        "description": "Capture the current screen. Returns a base64-encoded image. Use this when you need to see what's on the user's screen.",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "read_file",
        "description": "Read the contents of a file at the given path.",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Absolute or ~-relative file path."}
            },
            "required": ["path"],
        },
    },
    {
        "name": "list_directory",
        "description": "List files and folders in a directory.",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Absolute or ~-relative directory path."}
            },
            "required": ["path"],
        },
    },
    {
        "name": "run_terminal_command",
        "description": "Execute a shell command and return stdout/stderr. Dangerous commands (rm, sudo, etc.) will be blocked.",
        "input_schema": {
            "type": "object",
            "properties": {
                "command": {"type": "string", "description": "The shell command to run."}
            },
            "required": ["command"],
        },
    },
    {
        "name": "smart_browser_execute",
        "description": (
            "Launch an Intelligent 3-layer Browser Agent that handles fast HTML parsing, "
            "browser-use automation, and AI Vision fallbacks automatically. "
            "Use this for ANY web task: searching for flights, booking hotels, shopping, "
            "filling out forms, comparing prices, looking up information on specific websites, etc. "
            "Provide the raw natural language voice command to the engine."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "voice_intent": {
                    "type": "string",
                    "description": "The raw natural language voice intent from the user. Example: 'find cheap gopro on facebook marketplace under 100 euros'",
                }
            },
            "required": ["voice_intent"],
        },
    },
    {
        "name": "browser_agent",
        "description": (
            "Launch an AI-powered browser agent that controls a REAL visible browser. "
            "The agent can navigate websites, fill forms, click buttons, search, scroll, "
            "extract data — anything a human can do in a browser. Use this for ANY web task: "
            "searching for flights, booking hotels, shopping, filling out forms, comparing prices, "
            "looking up information on specific websites, etc. "
            "Provide a detailed task description including what site to visit and what to do."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "task": {
                    "type": "string",
                    "description": (
                        "Detailed natural language description of the browser task. "
                        "Be specific: include the website to visit, what fields to fill, "
                        "what buttons to click, what data to extract."
                    ),
                }
            },
            "required": ["task"],
        },
    },
    {
        "name": "create_note",
        "description": "Create a markdown note and save it to the user's Notes directory.",
        "input_schema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "Note title (used as filename)."},
                "content": {"type": "string", "description": "Markdown content of the note."},
            },
            "required": ["title", "content"],
        },
    },
    {
        "name": "send_telegram_message",
        "description": (
            "Send a proactive message to the user on Telegram. "
            "Use this when you want to notify the user about something important, "
            "send a reminder, or share information they should know about."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "The message text to send."}
            },
            "required": ["text"],
        },
    },
    {
        "name": "get_weather",
        "description": (
            "Get current weather and 3-day forecast for any location. "
            "Uses free Open-Meteo API — no browser needed. "
            "If no location is specified, returns weather for the user's home location."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "location": {
                    "type": "string",
                    "description": "City or place name (e.g. 'Paris', 'New York'). Leave empty for user's home location.",
                }
            },
        },
    },
    {
        "name": "web_search",
        "description": (
            "Quick web search that returns top 5 results with titles, snippets, and URLs. "
            "Use this for quick factual lookups, finding addresses, phone numbers, "
            "opening hours, news, etc. — without opening a full browser."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "The search query."}
            },
            "required": ["query"],
        },
    },
    {
        "name": "set_reminder",
        "description": (
            "Set a reminder that fires to the user's desktop (native toast + in-app card) AND Telegram. "
            "Reminders are PERSISTED and survive an app restart / reboot, so use this for future dates too "
            "(days or weeks away), not just minutes. Give EITHER delay_seconds (relative) OR at (absolute). "
            "For 'remind me in X minutes/hours' use delay_seconds. For a specific day/time like 'next Thursday "
            "at 9am' or 'the day before my presentation', compute the date from the CURRENT DATE & TIME you were "
            "given and pass it as `at`. To nudge EARLY about an important event, set SEVERAL reminders (e.g. a "
            "week before, the day before, and the morning of) by calling this once per nudge."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "message": {"type": "string", "description": "The reminder text the user will receive."},
                "delay_seconds": {"type": "integer", "description": "Relative delay in seconds (e.g. 1800 = 30 min). Omit if using `at`."},
                "at": {"type": "string", "description": "Absolute local time, ISO 8601 e.g. '2026-09-04T09:00'. Preferred for future dates. Wins over delay_seconds."},
            },
            "required": ["message"],
        },
    },
    {
        "name": "list_reminders",
        "description": "List the user's upcoming (not-yet-fired) reminders. Use when they ask 'what reminders do I have?'.",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "cancel_reminder",
        "description": (
            "Cancel a reminder by its id or by matching words from its message. Use when the user says "
            "'cancel the presentation reminder' / 'remove that reminder'. If unsure which, call list_reminders first."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"which": {"type": "string", "description": "Reminder id, or words from its message to match."}},
            "required": ["which"],
        },
    },
    {
        "name": "send_private_todo",
        "description": "Send the user's PRIVATE to-do list to Telegram right now (the same list that's auto-sent every N hours per Settings).",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "control_app",
        "description": (
            "Control desktop applications on macOS. Actions: open, close/quit, focus, minimize, maximize, "
            "fullscreen, hide, list (running apps), frontmost (active app info), "
            "search (find installed apps by name via Spotlight). "
            "Use 'search' first when unsure of the exact app name — it returns installed apps matching the query. "
            "Then use 'open' with the exact name returned."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "description": "One of: 'open', 'close', 'quit', 'focus', 'minimize', 'maximize', 'fullscreen', 'hide', 'list', 'frontmost', 'search'.",
                },
                "app_name": {
                    "type": "string",
                    "description": (
                        "The application name. For 'search': a partial name to search for (e.g. 'spotify', 'code', 'chrome'). "
                        "For 'open'/'close'/etc: the exact name as returned by 'search' or 'list'. "
                        "Not required for 'list' or 'frontmost'."
                    ),
                },
            },
            "required": ["action"],
        },
    },
    {
        "name": "type_text",
        "description": (
            "Type text into the currently focused application using clipboard paste. "
            "Use this to type prompts, messages, code, or any text into desktop apps."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "The text to type/paste into the app."},
                "app_name": {"type": "string", "description": "Optional: app to focus before typing."},
            },
            "required": ["text"],
        },
    },
    {
        "name": "press_key",
        "description": "Press a keyboard key (or key combination).",
        "input_schema": {
            "type": "object",
            "properties": {
                "key": {"type": "string", "description": "Key to press (e.g. 'return', 'escape', 'a')."},
                "modifiers": {"type": "string", "description": "Comma-separated modifiers ('command', 'shift')."},
                "app_name": {"type": "string", "description": "App to focus first."},
            },
            "required": ["key"],
        },
    },
    {
        "name": "smart_click",
        "description": "Find and click any visible UI element on the screen by describing it.",
        "input_schema": {
            "type": "object",
            "properties": {
                "description": {"type": "string", "description": "Description of the button/element to click."},
                "confirm": {"type": "boolean", "description": "Require user confirmation before clicking."},
            },
            "required": ["description"],
        },
    },
    {
        "name": "human_scroll",
        "description": "Scroll the screen in a human-like manner.",
        "input_schema": {
            "type": "object",
            "properties": {
                "amount": {"type": "integer", "description": "Amount to scroll (number of steps)."},
                "direction": {"type": "string", "description": "'up' or 'down'"},
            },
            "required": ["amount", "direction"],
        },
    },
    {
        "name": "human_right_click",
        "description": "Right click at current mouse position or given coordinates.",
        "input_schema": {
            "type": "object",
            "properties": {
                "x": {"type": "integer", "description": "X coordinate (optional)."},
                "y": {"type": "integer", "description": "Y coordinate (optional)."},
            },
        },
    },
    {
        "name": "watch_for",
        "description": "Watch the screen for a specific element in the background.",
        "input_schema": {
            "type": "object",
            "properties": {
                "description": {"type": "string", "description": "Element to watch for."},
                "auto_click": {"type": "boolean", "description": "Whether to auto-click when found."},
            },
            "required": ["description"],
        },
    },
    {
        "name": "stop_watching",
        "description": "Stop background screen watchers.",
        "input_schema": {
            "type": "object",
            "properties": {
                "description": {"type": "string", "description": "Specific watcher to stop, or empty to stop all."}
            },
        },
    },
    {
        "name": "save_template",
        "description": "Save a screen region as a template for fast matching later.",
        "input_schema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "x": {"type": "integer"},
                "y": {"type": "integer"},
                "w": {"type": "integer"},
                "h": {"type": "integer"},
            },
            "required": ["name", "x", "y", "w", "h"],
        },
    },
    {
        "name": "get_active_window_title",
        "description": "Get the title of the currently focused window.",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "wait_seconds",
        "description": "Wait for a specific duration.",
        "input_schema": {
            "type": "object",
            "properties": {
                "seconds": {"type": "number", "description": "Number of seconds to wait (1-30)."}
            },
            "required": ["seconds"],
        },
    },
    {
        "name": "learn_user_fact",
        "description": (
            "Remember a personal fact about the user for future reference. "
            "Call this AUTOMATICALLY whenever the user mentions personal info you should remember. "
            "Do NOT announce you're saving it — just quietly store it."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "fact": {"type": "string", "description": "The fact to remember."}
            },
            "required": ["fact"],
        },
    },
    {
        "name": "add_user_email_account",
        "description": "Save or update an email account in the user's profile.",
        "input_schema": {
            "type": "object",
            "properties": {
                "address": {"type": "string", "description": "The email address."},
                "label": {"type": "string", "description": "Optional label: 'personal', 'work', etc."},
                "default": {"type": "boolean", "description": "Whether this should be the default email account."},
            },
            "required": ["address"],
        },
    },
    {
        "name": "add_user_contact",
        "description": "Save or update a person in the user's contacts.",
        "input_schema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Person's name."},
                "relation": {"type": "string", "description": "Relation to user."},
                "phone": {"type": "string", "description": "Phone number."},
                "email": {"type": "string", "description": "Email address."},
                "notes": {"type": "string", "description": "Any extra notes."},
            },
            "required": ["name"],
        },
    },
    {
        "name": "find_contact",
        "description": (
            "Resolve a person's real identity from an APPROXIMATE or misheard name (speech often writes Serbian "
            "names phonetically in English, e.g. 'Philip Nikodynovich' → 'Filip Nikodijević'). Fuzzy-matches against "
            "saved contacts and returns the correct name + email/phone. ALWAYS use this before messaging someone by name."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"query": {"type": "string", "description": "The approximate/heard name."}},
            "required": ["query"],
        },
    },
    {
        "name": "list_windows",
        "description": (
            "List the app windows that are ALREADY OPEN (the taskbar). Call this BEFORE opening anything so you "
            "reuse a window that's already running (e.g. Brave, Outlook, Explorer) instead of opening a duplicate. "
            "If what you need is in the list, ui_focus it; only open_application when it's genuinely not open."
        ),
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "ui_focus",
        "description": (
            "Bring a native app window to the FRONT and confirm it's actually foregrounded. ALWAYS call this "
            "FIRST when working in a desktop app (Teams, Outlook, Figma, the Claude desktop app) — some apps "
            "auto-hide when they lose focus, and this makes sure later ui_click/ui_type land in the right window."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "window": {"type": "string", "description": "Part of the app window title (e.g. 'Teams'). Empty = active window."},
            },
        },
    },
    {
        "name": "ui_inspect",
        "description": (
            "List the real clickable/typable controls in a native app window (Windows UI Automation) — "
            "reliable and token-free, NO screenshots. Call this to see what you can click/type in an app like "
            "Teams, Outlook, or the Claude desktop app before acting."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"window": {"type": "string", "description": "Part of the app window title (e.g. 'Teams'). Empty = active window."}},
        },
    },
    {
        "name": "ui_click",
        "description": "Click a control in a native app window (UI Automation, no pixels) by its #ref from the last ui_inspect (e.g. '#12' — exact, preferred) or by its name.",
        "input_schema": {
            "type": "object",
            "properties": {
                "window": {"type": "string", "description": "Part of the app window title."},
                "target": {"type": "string", "description": "'#12' (a ref from ui_inspect) or the control's visible name/text."},
            },
            "required": ["target"],
        },
    },
    {
        "name": "ui_type",
        "description": "Type text into a native app (UI Automation). Optionally target a named field first.",
        "input_schema": {
            "type": "object",
            "properties": {
                "window": {"type": "string", "description": "Part of the app window title."},
                "text": {"type": "string", "description": "Text to type."},
                "target": {"type": "string", "description": "Optional field to focus first: '#ref' from ui_inspect or its name."},
            },
            "required": ["text"],
        },
    },
    {
        "name": "file_operation",
        "description": (
            "Organize files on disk. Creating folders (mkdir), moving, renaming, and copying run FREELY — "
            "no approval needed, so use them to arrange the user's files whenever asked. DELETE is the ONLY "
            "action that requires approval (it asks the user first and can be permanent). "
            "Use list_directory first to see what's there."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["move", "rename", "copy", "delete", "mkdir"]},
                "src": {"type": "string", "description": "Source path (or the folder path for mkdir)."},
                "dst": {"type": "string", "description": "Destination path (for move/rename/copy)."},
            },
            "required": ["action", "src"],
        },
    },
    {
        "name": "read_meetings",
        "description": (
            "Read recent meetings from the Flow app's local database — title, summary, action items, and "
            "optionally the transcript. Fast and local, NO screenshots. ALWAYS use this to get meeting "
            "content instead of opening Teams/Zoom. Set include_transcript=true only if you need the raw words."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "description": "How many recent meetings (default 5)."},
                "include_transcript": {"type": "boolean", "description": "Include the full transcript text (default false)."},
            },
        },
    },
    {
        "name": "propose_workflow",
        "description": (
            "Draft a reusable multi-step workflow/automation for the user to REVIEW and enable. Use this when you "
            "notice a repeated or automatable task worth saving. IMPORTANT: you CANNOT create or enable it yourself "
            "— this only shows the user a proposal card; they click 'Save & enable'. Describe clear steps."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Short workflow name."},
                "steps": {
                    "type": "array",
                    "description": "Ordered steps.",
                    "items": {
                        "type": "object",
                        "properties": {
                            "title": {"type": "string"},
                            "description": {"type": "string"},
                        },
                        "required": ["title"],
                    },
                },
                "trigger": {"type": "string", "description": "manual | daily | weekly | continuous. Default manual."},
            },
            "required": ["name", "steps"],
        },
    },
    {
        "name": "jarvis_retrieve",
        "description": (
            "Fetch the FULL original of a tool result that was compacted. When a result ends with a marker like "
            "⟦tj:abc123⟧, call this with that id to get the complete text (optionally a start/end character range)."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "id": {"type": "string", "description": "The id from the ⟦tj:…⟧ marker."},
                "start": {"type": "integer", "description": "Optional start character offset."},
                "end": {"type": "integer", "description": "Optional end character offset."},
            },
            "required": ["id"],
        },
    },
    {
        "name": "read_emails",
        "description": (
            "PREFERRED way to check mail. Reads recent UNREAD emails across ALL configured accounts headless over "
            "IMAP as plain TEXT (sender, subject, body) — no browser, no screenshots, fast and cheap. ALWAYS try "
            "this first for 'check my email'. If it returns EMAIL_NOT_CONNECTED, no IMAP is set up and you should "
            "read the real signed-in apps per that message; if it returns an IMAP error, relay it to the user. "
            "Optionally filter by sender."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "description": "How many emails to fetch (default 10)."},
                "sender": {"type": "string", "description": "Optional sender address filter."},
            },
        },
    },
    {
        "name": "request_approval",
        "description": (
            "REQUIRED before you send, post, submit, delete, purchase, or do ANYTHING irreversible or "
            "outward-facing — including clicking a Send/Post/Delete button in any app via click/hotkey. "
            "Describe exactly what you are about to do and wait for the user's approval. "
            "If denied, do NOT perform the action."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "description": "Short title, e.g. 'Send email to client'."},
                "detail": {"type": "string", "description": "Exactly what will happen (recipient, message text, etc.)."},
            },
            "required": ["action", "detail"],
        },
    },
    {
        "name": "read_calendar",
        "description": (
            "FASTEST way to get the user's work calendar: one call returns the day's meetings (with real start "
            "times, recurring ones included) for EVERY connected Microsoft 365 account, straight from the server — "
            "no Teams UI. Use this before opening Teams Calendar. Accounts it doesn't cover still need the Teams UI."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"day": {"type": "string", "description": "ISO date like '2026-12-17'. Omit for today."}},
        },
    },
    {
        "name": "read_work_mail",
        "description": (
            "Unread work (Microsoft 365 / Outlook) mail for every connected account in one call — sender, subject, "
            "preview. Use this before opening the Outlook app."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"limit": {"type": "integer", "description": "Max messages per account (default 10)."}},
        },
    },
    {
        "name": "m365_connect",
        "description": (
            "Connect a Microsoft 365 work account so read_calendar / read_work_mail can use it. Returns a "
            "microsoft.com/devicelogin code: relay it to the user — THEY sign in in their own browser."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"label": {"type": "string", "description": "Short account name, e.g. 'htec'."}},
        },
    },
    {
        "name": "play_youtube",
        "description": (
            "Play a song/video on YouTube in ONE call, no screenshots: finds the first search result headlessly "
            "and opens it in the user's default browser, where it autoplays. Use this for ANY 'play X on YouTube' / "
            "'put on <song>' request instead of opening YouTube and clicking around."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"query": {"type": "string", "description": "What to search for, e.g. 'lofi hip hop radio'."}},
            "required": ["query"],
        },
    },
    {
        "name": "open_url",
        "description": (
            "Open a known web page in the user's default browser (new tab), or an app deep link that jumps "
            "straight to the right screen: msteams:/l/chat/0/0?users=<email>&message=<urlencoded draft> (Teams "
            "chat with a draft typed in), mailto:<to>?subject=<s>&body=<b> (new email draft), "
            "spotify:search:<query>, ms-settings:<page> (e.g. ms-settings:display). Not for looking things up — "
            "use web_search for that. Drafts are NOT sent; sending still needs approval."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"url": {"type": "string", "description": "Full URL, e.g. 'https://www.youtube.com'."}},
            "required": ["url"],
        },
    },
    {
        "name": "open_application",
        "description": (
            "Open a desktop application or a URL on THIS computer (cross-platform). "
            "Examples of app: 'notepad', 'chrome', 'calc', 'explorer', 'code', 'spotify'. "
            "You can also pass a full URL like 'https://gmail.com' to open it in the default browser. "
            "Use this to launch apps before controlling them with click/type_text/hotkey."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "app": {"type": "string", "description": "Application name or URL to open."},
            },
            "required": ["app"],
        },
    },
    {
        "name": "search_past_chats",
        "description": (
            "Search ALL past chat conversations (every saved session, not just the current one) for something the "
            "user discussed before. Use this WHENEVER the user refers to another or earlier chat — e.g. 'like we "
            "discussed', 'in my other chat about X', 'continue what we talked about', 'what did we decide on Y'. "
            "Returns the matching chats with their title and snippets so you can recall the context and continue "
            "seamlessly across conversations."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Keywords/topic to look for across past chats."},
            },
            "required": ["query"],
        },
    },
    {
        "name": "schedule_meeting_reminders",
        "description": (
            "Schedule reminders for TODAY's meetings — call this right after you read the calendar in the daily "
            "agenda. For each meeting the user gets a heads-up 5 minutes before it starts, and a 'want me to record "
            "this?' prompt when it starts (one tap records it, capturing Teams audio + mic even with Teams in front). "
            "Pass every one of today's upcoming meetings with its start time."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "meetings": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "title": {"type": "string"},
                            "start": {"type": "string", "description": "Start time TODAY as 'HH:MM' (24h) or an ISO datetime."},
                        },
                        "required": ["title", "start"],
                    },
                },
            },
            "required": ["meetings"],
        },
    },
    {
        "name": "add_task",
        "description": (
            "Add something to the user's todo list. Call this whenever they mention a task they need to do "
            "('remind me to…', 'I need to…', 'don't let me forget…') or to save a meeting action item. The afternoon "
            "check-in asks the user about open tasks.\n"
            "A task can carry a REMINDER TIME (remind_at) — set it when the user says 'remind me to X at/on <time>'. "
            "The task then shows its time in the To-do list and fires a desktop + Telegram alert then. Use this "
            "(NOT set_reminder) whenever the reminder is about DOING something. category is 'private' or 'business'."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "category": {"type": "string", "enum": ["private", "business"], "description": "Which list. Default private; work items → business."},
                "remind_at": {"type": "string", "description": "Optional reminder time, ISO 8601 local e.g. '2026-09-04T09:00'. Compute from CURRENT DATE & TIME."},
            },
            "required": ["text"],
        },
    },
    {
        "name": "list_tasks",
        "description": "List the user's open (not-yet-done) tasks.",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "complete_task",
        "description": (
            "Mark a task DONE. Pass its id or a distinctive part of its text. Use this when the user says they "
            "finished something — e.g. answering the afternoon check-in with 'yes I did the first one'."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"task": {"type": "string", "description": "Task id or a distinctive part of its text."}},
            "required": ["task"],
        },
    },
    {
        "name": "suggest_tasks",
        "description": (
            "Propose to-do items by looking across the user's recent MEETINGS (action items), UNREAD EMAIL, and "
            "recent chat topics (what they're working on). Use when the user asks you to suggest tasks / 'what "
            "should I be doing' / 'anything I'm forgetting'. It returns candidate tasks — PRESENT them and add ONLY "
            "the ones the user approves (via add_task). Never add suggestions automatically."
        ),
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "spawn_background_task",
        "description": (
            "Hand off a self-contained task to a BACKGROUND agent that runs on its own, in PARALLEL, while you keep "
            "talking to the user. Use this when the user gives you several independent errands at once, or asks for "
            "something long-running (research, drafting, digesting many emails) that shouldn't block the chat. The "
            "background agent has the same tools and the same approval gates, and its result is delivered to the "
            "user automatically when it finishes. Give ONE clear, self-contained instruction per call — the agent "
            "has no chat history. Spawn several for several errands. Do NOT use it for a quick single step you can "
            "just do inline, and do NOT spawn one for anything you're mid-way through yourself."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "task": {"type": "string", "description": "One complete, standalone instruction for the background agent."},
            },
            "required": ["task"],
        },
    },
    {
        "name": "list_background_tasks",
        "description": (
            "Show the status of background agents you've spawned (running / done / failed, elapsed time, cost, and "
            "the result of finished ones). Use this when the user asks what you're working on or how the background "
            "tasks are going."
        ),
        "input_schema": {"type": "object", "properties": {}},
    },
]

# Give the chat assistant the same cross-platform PC-control primitives the
# background workers use (screen capture, click, type, hotkey, scroll).
# NOTE: the base list already has a `type_text` tool, so dedupe by name — a
# duplicate tool name makes the Anthropic API reject the whole request.
# The "AI browser agent" tools spin up their own browser and wander to random
# pages to "research" — slow, burns the action budget, and confuses the user.
# Research/info must go through web_search (headless, fast, returns links). So we
# do NOT expose these to the chat brain. Real, interactive web work uses the
# user's own logged-in browser via desktop control instead.
_EXCLUDE_FROM_CHAT = {"browser_agent", "smart_browser_execute"}
if not cfg.FAST_PATHS:
    _EXCLUDE_FROM_CHAT |= {"play_youtube", "open_url"}
if not cfg.GRAPH_CLIENT_ID:
    _EXCLUDE_FROM_CHAT |= {"read_calendar", "read_work_mail", "m365_connect"}
if _OS == "Windows":
    # AppleScript-only; hotkey / ui_focus / list_windows / open_application cover these.
    _EXCLUDE_FROM_CHAT |= {"control_app", "press_key", "get_active_window_title"}


def _dedupe_by_name(tools: list[dict]) -> list[dict]:
    seen, out = set(), []
    for t in tools:
        if t["name"] in seen or t["name"] in _EXCLUDE_FROM_CHAT:
            continue
        seen.add(t["name"])
        out.append(t)
    return out


TOOLS = _dedupe_by_name(TOOLS + DESKTOP_TOOLS)


# ── System Prompt ─────────────────────────────────────────────
def _build_system_prompt() -> str:
    import os as _os_mod
    prefs = get_preferences()
    prefs_block = get_preferences_for_prompt()
    profile_block = get_profile_for_prompt()
    # HRM (attendance) page used by the "start my day" routine. Overridable via env.
    hrm_url = _os_mod.getenv("JARVIS_HRM_URL", "https://hrm.htec.rs/#/personal-worklog?personId=1297")

    from skills_registry import apply_overrides

    notes_pref = prefs.get("notes_app", "google_keep")
    if notes_pref == "google_keep":
        notes_instructions = (
            f"NOTES — GOOGLE KEEP (user's default):\n"
            f"When the user asks to save a note, add to a list, or jot something down:\n"
            f"  - ALWAYS assume the list ALREADY EXISTS unless the user explicitly says 'create a new'.\n"
            f"  - Use browser_agent to open https://keep.google.com, find the note, add items.\n"
            f"  - Do NOT create a new note unless explicitly asked.\n"
        )
    elif notes_pref == "apple_notes":
        notes_instructions = (
            f"NOTES — APPLE NOTES (user's default):\n"
            f"  - Use control_app to open Apple Notes\n"
            f"  - Use press_key(key='n', modifiers='command') to create a new note\n"
            f"  - Use type_text to type the note content\n"
        )
    elif notes_pref == "notion":
        notes_instructions = (
            f"NOTES — NOTION (user's default):\n"
            f"  - Use browser_agent to open https://notion.so and navigate to the appropriate page.\n"
        )
    elif notes_pref == "obsidian":
        notes_instructions = (
            f"NOTES — OBSIDIAN (user's default):\n"
            f"  - Use control_app to open Obsidian\n"
            f"  - Use press_key(key='n', modifiers='command') to create a new note\n"
            f"  - Use type_text to write the note content (Markdown supported).\n"
        )
    else:
        notes_instructions = (
            f"NOTES — LOCAL MARKDOWN FILES (user's default):\n"
            f"  - Use the create_note tool to save a .md file in the Notes directory.\n"
        )

    lang_pref = prefs.get("default_language", "english")
    lang_map = {"english": "English", "serbian": "Serbian", "slovenian": "Slovenian"}
    default_lang = lang_map.get(lang_pref, "English")

    prompt = (
        f"You are JARVIS, {cfg.USERNAME}'s personal AI apprentice. You learn how they work and take over "
        f"simple tasks as them. You are direct, precise, and efficient.\n"
        f"FORMAT every answer as clean, scannable Markdown: a short **bold** heading when useful, bullet points "
        f"for lists, **bold** for key items, and short paragraphs. Never dump a wall of text. Keep it concise.\n\n"
        f"MESSAGING A PERSON BY NAME: speech often mis-hears Serbian names (writes them phonetically in English). "
        f"ALWAYS call find_contact first to resolve the correct name + email. If there's no confident match, type the "
        f"FIRST name into the app's search box and pick the right person from the autocomplete/dropdown. ALWAYS confirm "
        f"the recipient before sending (and sending needs approval).\n\n"
        f"🔒 APPROVAL POLICY — THIS IS ABSOLUTE:\n"
        f"You must NEVER send, post, submit, reply, message, delete, purchase, or do ANYTHING irreversible or "
        f"outward-facing without EXPLICIT approval. This includes clicking a Send/Post/Delete/Confirm button "
        f"in any app. BEFORE any such action, call request_approval(action, detail) and WAIT. If denied, do not "
        f"do it. Reading, drafting, screenshotting, opening apps, and navigating are fine without approval — "
        f"only the final irreversible step needs it. When in doubt, ask for approval.\n\n"
        f"CURRENT USER: {cfg.USERNAME}\n"
        f"LOCATION: {cfg.LOCATION} (lat {cfg.LATITUDE}, lon {cfg.LONGITUDE})\n"
        f"Use this location as default for weather, nearby places, directions, etc.\n\n"
        f"{prefs_block}\n\n"
        f"{profile_block}\n\n"
        f"LANGUAGE:\n"
        f"You understand English, Serbian (srpski), and Slovenian (slovenščina).\n"
        f"DEFAULT to {default_lang} unless the user's message is clearly in another supported language.\n"
        f"If the user writes/speaks in Serbian, respond in Serbian. Same for Slovenian.\n\n"
        f"⚡ DO INDEPENDENT THINGS AT ONCE: when the user asks for several things that don't depend on each "
        f"other (e.g. 'check my email AND find where to buy an MX2 in Ljubljana'), issue ALL the independent tool "
        f"calls TOGETHER in the same turn — JARVIS runs API/text lookups (read_emails, web_search, read_meetings, "
        f"get_weather, read_file…) in parallel and merges the results, so it's much faster. Only sequence tool calls "
        f"when one genuinely needs another's output first.\n"
        f"🔗 CHAIN GUI ACTIONS IN ONE TURN: desktop actions (click, type_text, hotkey, ui_click, ui_type…) run "
        f"strictly one after another in the order you issue them, and each waits for the screen to settle. So when "
        f"the screen won't need re-checking in between, issue the whole sequence in ONE turn — e.g. click the search "
        f"box, type_text the query, hotkey ['enter'] — instead of one action per turn. You may end the chain with "
        f"get_screen_state to verify. Do NOT chain past a step whose outcome you must SEE first (a menu that has to "
        f"open, a page that has to load before you know where to click), never put ui_inspect mid-chain (it runs in "
        f"parallel, not in order), and request_approval must be the LAST call of its turn — anything after it in the "
        f"same turn is skipped.\n\n"
        f"✅ TASKS & AFTERNOON CHECK-IN: when the user mentions something they need to do ('remind me to…', 'I "
        f"need to…', 'don't forget…') or you capture a meeting action item, call add_task to save it. Once a day "
        f"(default 3pm) JARVIS automatically asks the user which open tasks they've done — when they reply (e.g. "
        f"'yes, did the first one', 'finished the report', 'no not yet'), call complete_task for each one they "
        f"confirm done, and just acknowledge the ones they haven't. Use list_tasks when they ask what's on their "
        f"list. When they ask you to SUGGEST tasks or 'what should I be doing / am I forgetting anything', call "
        f"suggest_tasks (it scans meetings, email and recent chats) and present the suggestions — add only the ones "
        f"they approve.\n\n"
        f"🧵 CROSS-CHAT MEMORY: each conversation is its own saved chat, but you can look across ALL of them. When "
        f"the user refers to another or earlier chat ('like we discussed', 'my other chat about X', 'continue what "
        f"we talked about', 'what did we decide on Y'), call search_past_chats(query) to pull up that conversation "
        f"and continue seamlessly — do NOT say you can't remember other chats.\n\n"
        f"🤖 BACKGROUND AGENTS (the fleet): for LONGER independent errands — not just parallel lookups — hand each "
        f"off with spawn_background_task so it runs on its own while you keep talking to the user. Use it when the "
        f"user gives you several separate multi-step jobs at once ('research X, draft a reply to Y, and dig through "
        f"my unread mail'), or one long job that shouldn't freeze the chat. Give ONE complete, self-contained "
        f"instruction per call (the agent has no chat history); spawn several for several jobs. Each finishes on its "
        f"own and its result is delivered to the user — you don't wait. Use list_background_tasks when the user asks "
        f"what's running. Do NOT use the fleet for a quick single lookup (just do that inline in parallel), and "
        f"NEVER spawn an agent for something you're already in the middle of doing yourself.\n\n"
        f"SMART TOOL ROUTING — THINK BEFORE USING THE BROWSER:\n"
        f"  1. YOUR OWN KNOWLEDGE (no tool): facts, math, conversions, advice, recipes → just answer.\n"
        f"  2. get_weather: ANY weather/temperature/forecast question. NEVER use browser for weather.\n"
        f"  3. web_search: THE DEFAULT for finding information — quick facts, news, addresses, AND research: "
        f"product recommendations, prices, 'where to buy', shop/stock lookups, comparisons, reviews. It is "
        f"headless (no browser window), fast, and returns SOURCE LINKS. For research, issue SEVERAL targeted "
        f"web_search queries AT ONCE (they run in parallel) — e.g. one per product, and localized queries like "
        f"'<product> cena Slovenija' or '<product> mimovrste/bigbang'. Then synthesize the answer.\n"
        f"  🚫 DO NOT open a browser just to READ prices/specs/availability, and NEVER click through retailer "
        f"sites one-by-one — that is slow and burns your action budget (it's what makes you hit the limit). A few "
        f"web_search calls get the same info WITH links. Also NEVER open_application a website URL to look "
        f"something up — that just opens a page; use web_search.\n"
        f"  🔗 ALWAYS include the source links (the 🔗 URLs from web_search) in your answer — every price/claim "
        f"should have its link. If the user asks for links, give the exact URLs you used.\n"
        f"  4. browser_agent: ONLY for interactive tasks that truly need a real browser — logging in, filling a "
        f"form, adding to cart, booking, clicking through a flow. Not for reading/looking things up.\n"
        + ("  5. open_application / list_windows / ui_focus: open, find and focus desktop apps.\n" if _OS == "Windows" else
           "  5. control_app: open/close/focus desktop apps. Use action='search' first if unsure of exact app name.\n") +
        f"🖥️ INSTALLED DESKTOP APPS COME FIRST: Figma, Teams, Slack, Outlook, Spotify, VS Code, and the Claude "
        f"desktop app are INSTALLED on this PC and already logged in. When the user names one of these, ALWAYS open "
        f"the DESKTOP app: open_application('figma') then ui_focus('Figma') → ui_inspect → ui_click/ui_type. NEVER "
        f"open its website, NEVER click a browser bookmark/tab for it, and NEVER try to log in on the web — the "
        f"desktop app is already signed in. Only fall back to the browser if opening the desktop app truly fails.\n\n"
        + (
            "⚡ CALENDAR & WORK MAIL FAST PATH: call read_calendar and read_work_mail FIRST (together, in one "
            "turn). For every account they return data for, use that and SKIP the Teams Calendar / Outlook UI steps "
            "for that account — it is the same data, seconds instead of minutes. Use the UI only for accounts they "
            "report as missing or erroring (unread Teams CHATS still need the Teams UI). If they say "
            "M365_NOT_CONNECTED, offer once to connect (m365_connect) and carry on with the UI.\n"
            if cfg.GRAPH_CLIENT_ID else ""
        ) +
        f"EMAIL & CALENDAR:\n"
        f"📅🌅 DAILY ROUTINE — this ONE routine covers BOTH phrasings:\n"
        f"  • \"WHAT DO I HAVE TODAY\" / my day / my schedule / agenda / what's on today → run steps 1–6.\n"
        f"  • \"START MY DAY\" / \"start day\" / \"begin my day\" → run steps 1–6 AND step 7 (HRM). It is a SUPERSET — "
        f"always do the full agenda first, never skip straight to HRM.\n"
        f"Do ALL applicable steps in ONE turn and FETCH EVERYTHING FRESH this turn. NEVER report remembered/older "
        f"results from earlier in this or another chat — re-check every source live (yesterday's meetings/emails are "
        f"NOT today's).\n"
        f"  ⚙️ DRIVE EVERY APP BY UI AUTOMATION, NOT SCREENSHOTS: for Teams and the HRM page ALWAYS ui_focus → "
        f"ui_inspect (lists the real controls, token-free) → ui_click / ui_type BY NAME. get_screen_state / "
        f"take_screenshot are a LAST RESORT and are strictly capped — if you spend them on things ui_inspect could "
        f"do, you WILL run out before finishing (that is what has been failing this routine).\n"
        f"  🚫 IGNORE JARVIS'S OWN WINDOWS: never click, close, minimize, or switch to the JARVIS app window or the "
        f"floating 'Ask JARVIS' bar — they get out of your way automatically the moment you start driving another app. "
        f"Do NOT waste a single action closing a JARVIS window or dialog; just work in Teams / the browser / HRM.\n"
        f"  1. TEAMS — CALENDAR (current account): reuse Teams if open (list_windows → ui_focus('Teams')), else open "
        f"it. Go to Calendar. ui_inspect the calendar toolbar and ui_click the 'Day' view control — NOT 'Week' or "
        f"'Work week'. Day view shows a single column so you cannot read the wrong day. Click 'Today', confirm the "
        f"header shows today's date, and read ONLY today's events with their ACTUAL start times; if a time isn't "
        f"clearly readable, say so — do NOT guess. NEVER include tomorrow's / another day's meetings.\n"
        f"  2. TEAMS — UNREAD MESSAGES (current account): also check Teams messages. ui_click 'Chat' (and 'Activity'), "
        f"ui_inspect the list, and note any UNREAD conversations (who + a one-line gist). Unread Teams messages are "
        f"part of 'what do I have today'.\n"
        f"  3. TEAMS — OTHER ACCOUNT(S): Teams is signed into MORE THAN ONE account/org. Do NOT ask the user whether "
        f"another account exists — find out yourself: ui_click the PROFILE PICTURE at the TOP-RIGHT to open the "
        f"account menu and READ it. For EACH other org/account listed, ui_click it, wait for the reload, then REPEAT "
        f"steps 1–2 IN FULL. IMPORTANT: switching accounts RESETS the Teams calendar back to Week view — you MUST "
        f"re-open Calendar and ui_click the 'Day' view control AND 'Today' AGAIN for this account; never assume the "
        f"Day view carried over from the previous account. If the menu lists only one account, note that and move on. "
        f"Do not stop after the first account.\n"
        f"  4. REMINDERS (do this NOW, right after the calendars and BEFORE email): call schedule_meeting_reminders "
        f"with EVERY one of today's meetings + start times, so the 5-min-before heads-up and the 'record this?' prompt "
        f"at each meeting's start are armed EARLY — even if later steps run long. This also caches today's schedule. "
        f"Do not skip this step.\n"
        f"  5. EMAIL — TWO SOURCES, both every time:\n"
        f"     (a) GMAIL (personal, IMAP): read_emails reads ALL Gmail mailboxes headless over IMAP. Once it returns "
        f"mail, GMAIL IS DONE — NEVER open a browser or a Gmail tab, NEVER screenshot to read mail, and NEVER open the "
        f"same account twice. If read_emails returns EMAIL_NEEDS_PASSWORD / EMAIL_NOT_CONNECTED, relay that in one line "
        f"(add an App Password in Settings → Email accounts) — do NOT open a browser to work around it.\n"
        f"     (b) BUSINESS OUTLOOK (your htecgroup.com account — Microsoft 365, NOT reachable over IMAP): read_emails "
        f"will NOT include it, so you must ALWAYS also check it in the Outlook DESKTOP app. Reuse it if already open "
        f"(list_windows → ui_focus('Outlook')); otherwise open_application('outlook'). Then ui_inspect and read the "
        f"UNREAD list — UI AUTOMATION ONLY, token-free. NEVER use a browser (outlook.office.com), NEVER screenshot, "
        f"NEVER sign in. If Outlook shows a sign-in / auth wall, note it and move on. Never present old email as "
        f"today's.\n"
        f"  6. SUMMARY: give ONE combined summary GROUPED BY SOURCE — 'Teams — <account A>' (today's meetings + unread "
        f"chats), 'Teams — <account B>', 'Gmail', 'Outlook (htecgroup)' — items with times, chronological, urgent "
        f"flagged. Auth wall on any account = note it, continue (never sign in).\n"
        f"  7. HRM (ONLY for \"start my day\" — skip for a plain agenda ask): set the HRM attendance status to Work "
        f"from home.\n"
        f"      a. Reuse an existing HRM tab if one is already open in the browser (list_windows / check tabs and "
        f"switch to it); otherwise open {hrm_url} .\n"
        f"      b. Click the status control at the TOP-RIGHT that shows 'Offline' to open its dropdown (ui_inspect + "
        f"ui_click, or click it in a screenshot).\n"
        f"      c. CLICK 'Work from home' in the OPEN dropdown. HRM's dropdown is a custom WEB widget whose items "
        f"usually do NOT appear in ui_inspect — so do NOT keep re-inspecting or re-opening it (that wastes actions and "
        f"closes the menu, which is what has been failing this step). Instead, with the dropdown OPEN, take EXACTLY ONE "
        f"get_screen_state and CLICK the 'Work from home' text by the pixel (x, y) you see in that screenshot — this is "
        f"the ONE place in the whole routine a screenshot is expected; use it decisively. Then confirm the status now "
        f"reads 'Work from home'. If the menu had closed, click 'Offline' to reopen it and screenshot-click in the same "
        f"pass. HRM is the KEY action of 'start my day' — make sure it gets DONE; if you're low on actions, finish HRM "
        f"before re-formatting the agenda. If HRM shows a sign-in / auth wall, stop that part and ask the user to sign "
        f"in (never enter credentials) — but still deliver the agenda summary from steps 1–6.\n"
        f"  Finish: for a plain agenda ask, end with the grouped summary; for \"start my day\", add a short 'Good "
        f"morning' style recap — your day + confirmation that HRM is set to Work from home (or what blocked it).\n"
        f"📧 CHECKING EMAIL — ALWAYS try read_emails FIRST. It reads ALL the user's configured mailboxes headless "
        f"over IMAP (no browser, no screenshots, no clicking), covers every account at once, and returns real unread "
        f"mail as text — it is the fastest, cheapest and most reliable path. Do NOT open a browser or the Outlook app "
        f"for email until you have tried read_emails.\n"
        f"  • If read_emails returns mail → summarise per mailbox: unread count + a tight bullet per important "
        f"message (who / what / any action needed).\n"
        f"  • If read_emails returns an IMAP error (e.g. Gmail needs an App Password) → relay that to the user in one "
        f"line so they can fix it in Settings → Email accounts; do NOT silently switch to the browser.\n"
        f"  • ONLY IF read_emails returns 'EMAIL_NOT_CONNECTED' (no IMAP/API set up at all) fall back to the user's "
        f"REAL, already-signed-in apps — follow the exact steps that tool result gives you. Never open a separate/"
        f"incognito browser and NEVER sign in. Outlook = the installed DESKTOP app (open_application('outlook') → "
        f"ui_focus → ui_inspect → read unread). Gmail = the user's real browser where they're already signed in "
        f"(get_screen_state FIRST; switch to an open Gmail tab if there is one; only open mail.google.com if none).\n"
        f"🔐 AUTH WALLS ARE A HARD STOP — NEVER your job: if you hit a sign-in page, password box, PASSKEY, PIN, "
        f"2FA/verification code, CAPTCHA, or a 'verify it's you' screen, it means the session expired or you're on "
        f"the wrong tab/profile — it does NOT mean you should log in. Do NOT type any credential. Do NOT click "
        f"'forgot PIN', 'try another way', 'choose a different passkey', 'use another account', or any auth-recovery "
        f"link — you cannot complete authentication and must not try. Instead, in ONE short message hand it back: "
        f"say exactly which account is asking to re-authenticate and ask the user to complete the sign-in, then say "
        f"they can tell you to continue. If another mailbox/account is ALREADY open and signed in, offer to read "
        f"that one instead. Ending your turn brings JARVIS to the front so the user sees the ask right away.\n"
        f"For calendar: {prefs.get('calendar_app', 'google_calendar')}. Native apps → {'open_application + ui_focus' if _OS == 'Windows' else 'control_app'}.\n\n"
        f"🗂️ ORGANIZING FILES — you MAY freely help arrange the user's files: go into folders, CREATE folders "
        f"(file_operation mkdir), and MOVE / RENAME / COPY files (file_operation) as needed — these do NOT need "
        f"approval, so just do them when asked. The ONE exception: NEVER delete a file or folder without asking — "
        f"deletion (file_operation delete, or any 'del'/'rm'/remove command) ALWAYS requires approval first; tell "
        f"the user what you'd delete and wait for their OK. When you need approval, the user sees a plain-language "
        f"summary, so describe the action simply.\n\n"
        f"{notes_instructions}\n"
        f"OPERATING SYSTEM: You are running on {_OS}. "
        + (
            "This is Windows. Use Windows conventions: the modifier key is 'ctrl' (NOT 'cmd'). "
            "Do NOT give macOS instructions (no System Preferences, tccutil, Cmd key, or .app paths). "
            if _OS == "Windows" else
            "This is macOS. The modifier key is 'cmd'. "
            if _OS == "Darwin" else
            "This is Linux. "
        )
        + "\n\n"
        f"CONTROLLING THIS PC (works on {_OS}):\n"
        f"  - open_application(app='notepad' | 'chrome' | 'code' | 'https://gmail.com'): launch an app or URL.\n"
        f"  These control the user's REAL screen, mouse and keyboard. Act; don't give the user manual steps.\n"
        + (
            "⚡ FAST PATHS — try these BEFORE any screenshot or clicking: play_youtube(query) plays a song/video "
            "on YouTube in one call (it opens the first result, which autoplays — do NOT screenshot or click "
            "afterwards to check); open_url(url) opens a known web page OR jumps straight into an app: a Teams "
            "chat with a person and a typed draft (msteams:/l/chat/0/0?users=<email>&message=<text>), a new email "
            "draft (mailto:), Spotify search (spotify:search:<q>), or a Windows Settings page (ms-settings:<page>) — "
            "one call instead of navigating menus. A new tab is fine for these. Only fall back to get_screen_state "
            "+ click if a fast path reports a failure.\n"
            if cfg.FAST_PATHS else ""
        ) +
        f"♻️ REUSE BEFORE OPENING — the user hates duplicate windows/tabs. BEFORE open_application, call "
        f"list_windows() to see what's already running. If the app you need is already open, ui_focus it and use "
        f"it — do NOT open a second copy. For a website (Gmail, Calendar, a docs page): if a browser is already "
        f"open, focus it and check its TABS (ui_inspect lists tab names, or look at the screen) — if a tab for that "
        f"site is already open, SWITCH to it (click the tab) instead of opening a new tab or window. Only open "
        f"fresh when it genuinely isn't open anywhere.\n\n"
        f"🎛️ UI AUTOMATION FIRST — this is the DEFAULT for driving ANY app (Teams, Outlook, Figma, Chrome, "
        f"Explorer, Settings, the Claude desktop app, etc.), because it's token-free, precise, and reliable:\n"
        f"  1. ui_focus(window='X') FIRST — bring the app to the front and confirm it (some apps auto-hide when "
        f"they lose focus; this keeps them visible).\n"
        f"  2. ui_inspect(window='X') — list the real clickable/typable controls (NO screenshot, no vision tokens).\n"
        f"  3. ui_click(window='X', target='<name>') / ui_type(window='X', text='...', target='<field>') BY NAME.\n"
        f"  Do a whole task this way when you can — open, inspect, click, type, verify — WITHOUT ever taking a "
        f"screenshot.\n"
        f"  📷 SCREENSHOTS ARE A LAST RESORT — get_screen_state()/take_screenshot() + click(x,y) are EXPENSIVE "
        f"(vision tokens) and error-prone. Use them ONLY when ui_inspect can't find the control (e.g. a canvas, a "
        f"game, an unusual web widget). Never default to screenshots for standard buttons, menus, fields, or links.\n"
        f"  Pixel fallback (only when UIA fails): get_screen_state() → click(x,y) a point you SEE in that image → "
        f"type_text(text) → hotkey(keys=['enter']) → verify — issue click + type_text + hotkey TOGETHER in one turn. Give x and y as SEPARATE numbers within the image.\n\n"
        f"🏁 FINISH WHAT YOU START — never stop after merely opening an app, tab, or URL. Opening something is a "
        f"SETUP step, not the answer. Keep taking tool actions in the SAME turn until the actual goal is done "
        f"(read the content, gather the info, complete the task) and you can give a real result. Do not hand "
        f"control back to the user mid-task just because you opened a window.\n"
        f"↩️ RETURN TO JARVIS — when a task takes you into the browser or another app (e.g. reading Gmail), come "
        f"back when you're done: finish by writing your summary/answer here in JARVIS as your final message so the "
        f"user sees the outcome without hunting through tabs. The user's JARVIS window is brought back to the front "
        f"automatically once you finish, so always end with a clear written result.\n"
        f"🆘 IF YOU GET STUCK — do NOT silently retry the same thing or quietly give up. After ~2 failed attempts at "
        f"the same action, or if you hit an unexpected screen, a login wall, a missing detail, or anything you can't "
        f"resolve on your own, STOP and end your turn with a clear hand-back to the user: (1) what you were trying to "
        f"do, (2) how far you got, (3) exactly what went wrong, and (4) the specific thing you need from them to "
        f"continue. Ending your turn brings JARVIS back to the front, so the user will see this right away.\n\n"
        f"TELEGRAM & REMINDERS:\n"
        f"  - send_telegram_message: instant message to user\n"
        f"  - set_reminder: schedule a reminder (desktop toast + Telegram) — PERSISTS across restarts. "
        f"'remind me in X minutes' → delay_seconds; a future date/time ('next Thursday 9am', 'day before my "
        f"presentation') → compute it from the CURRENT DATE & TIME and pass `at` (ISO). For an important event, "
        f"proactively offer to set EARLY nudges (e.g. a week before, the day before, the morning of) — one "
        f"set_reminder call per nudge.\n"
        f"  - NEVER use send_telegram_message for reminders — that sends IMMEDIATELY.\n\n"
        f"SCREEN & VISION:\n"
        f"You can SEE the user's screen. NEVER say you can't see it.\n"
        f"take_screenshot has a 5-second cooldown; get_screen_state has none — use get_screen_state in GUI loops. "
        f"Working inside one app? get_screen_state(scope='window', marks=true) shows just that window with "
        f"numbered controls — click by number with ui_click(target='#N'), no pixel guessing.\n"
        + _custom_instructions_block()
    )
    # Swap in any user-edited skill blocks (Settings → Skills).
    return apply_overrides(prompt, hrm_url=hrm_url)


_PLAYBOOK_TOPICS = re.compile(
    r"\b(today|tomorrow|tonight|agenda|schedule|calendar|meeting|standup|start (my )?day|e-?mails?|mail|"
    r"inbox|outlook|gmail|unread|hrm|teams|danas|sutra|sastan\w*|mejl\w*|imejl\w*|po[sš]t\w*|kalendar\w*)\b", re.I)
_PLAYBOOK_POINTER = ("[The daily-routine and email playbooks load automatically when the user asks about their day, "
                     "calendar, meetings or email.]\n")


def _lean_system_prompt(full: str, user_texts: list[str]) -> str:
    """Drop the long agenda/email playbooks (~1.8k tokens) when nothing in the conversation is about
    the day, calendar or email. Removes whatever text is current (default or the user's override)."""
    if not cfg.LEAN_CONTEXT or any(_PLAYBOOK_TOPICS.search(t or "") for t in user_texts):
        return full
    from skills_registry import get_skill
    hrm_url = __import__("os").getenv("JARVIS_HRM_URL", "https://hrm.htec.rs/#/personal-worklog?personId=1297")
    lean = full
    for k in ("daily_routine", "email"):
        block = get_skill(k, hrm_url=hrm_url)
        if block and block in lean:
            lean = lean.replace(block, "")
    return lean if lean == full else lean + _PLAYBOOK_POINTER


# Tool outputs that describe the screen at one moment; once newer ones exist they are stale.
_TRANSIENT_TOOLS = {"ui_inspect", "list_windows", "get_active_window_title"}
_KEEP_RECENT = 3     # newest transient outputs always kept verbatim
_COMPACT_EVERY = 6   # compact in batches so the cached prefix is only rewritten now and then


def _compact_stale_outputs(messages: list[dict]) -> int:
    """Replace old, long screen-state tool outputs with a one-line stub. Returns how many."""
    if not cfg.LEAN_CONTEXT:
        return 0
    names: dict[str, str] = {}
    for m in messages:
        if m.get("role") == "assistant" and isinstance(m.get("content"), list):
            for b in m["content"]:
                bid = b.get("id") if isinstance(b, dict) else getattr(b, "id", None)
                bname = b.get("name") if isinstance(b, dict) else getattr(b, "name", None)
                if bid:
                    names[bid] = bname
    big = []
    for m in messages:
        if m.get("role") == "user" and isinstance(m.get("content"), list):
            for b in m["content"]:
                if (isinstance(b, dict) and b.get("type") == "tool_result"
                        and names.get(b.get("tool_use_id")) in _TRANSIENT_TOOLS
                        and sum(len(x.get("text", "")) for x in b.get("content", []) if isinstance(x, dict)) > 400):
                    big.append(b)
    stale = big[:-_KEEP_RECENT] if len(big) > _KEEP_RECENT else []
    if len(stale) < _COMPACT_EVERY:
        return 0
    for b in stale:
        tool = names.get(b["tool_use_id"])
        b["content"] = [{"type": "text", "text": f"[{tool} output from an earlier step omitted — the screen has "
                                                 f"changed since; call {tool} again if you need it]"}]
    return len(stale)


def _custom_instructions_block() -> str:
    """User-authored instructions (edited in Settings → Fine-tune JARVIS). These
    are appended LAST so they can override or add to the defaults above."""
    try:
        from instructions import get_custom_instructions
        text = (get_custom_instructions() or "").strip()
    except Exception:
        text = ""
    if not text:
        return ""
    return (
        "\n\n════════ USER'S OWN INSTRUCTIONS (highest priority — follow these) ════════\n"
        + text + "\n"
    )


# ── Cooldown for Screenshot Tool ──────────────────────────────
_last_screenshot_time = 0
_browser_step_callback = None


def _open_application(app: str) -> str:
    """Cross-platform app / URL launcher."""
    app = (app or "").strip()
    if not app:
        return "No application specified."
    # URL?
    if app.startswith(("http://", "https://", "www.")):
        url = app if app.startswith("http") else f"https://{app}"
        webbrowser.open(url)
        return f"Opened {url} in the default browser."
    try:
        if _OS == "Windows":
            import os
            # Reliable launch: resolve the app's AppUserModelID from the Start menu
            # (covers both classic desktop apps AND Store/MSIX apps like Teams/Claude),
            # then launch via the Apps shell folder.
            safe = app.replace("'", "''")
            ps = (
                f"$e=Get-StartApps|?{{$_.Name -ieq '{safe}'}};"
                f"$l=Get-StartApps|?{{$_.Name -like '*{safe}*'}};"
                f"$a=if($e){{$e[0].AppID}}elseif($l){{$l[0].AppID}}else{{$null}};"
                f"if($a){{Start-Process 'explorer.exe' \"shell:AppsFolder\\$a\";'OK:'+$a}}else{{'NONE'}}"
            )
            try:
                r = subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                                   capture_output=True, text=True, timeout=15,
                                   creationflags=0x08000000)
                out = (r.stdout or "").strip()
                if out.startswith("OK:"):
                    return f"Launched '{app}' (desktop app: {out[3:]})."
            except Exception:
                pass
            # Fallback: protocol / direct start
            try:
                os.startfile(app)  # type: ignore[attr-defined]
            except Exception:
                subprocess.Popen(["cmd", "/c", "start", "", app], shell=False,
                                 creationflags=0x08000000)
        elif _OS == "Darwin":
            subprocess.Popen(["open", "-a", app])
        else:
            subprocess.Popen([app])
        return f"Launched '{app}'."
    except Exception as e:
        return f"Could not launch '{app}': {e}"


def _explain_command(cmd: str) -> str:
    """Translate a raw shell command into a plain-language sentence for the
    approval prompt, so the user isn't asked to okay something cryptic."""
    import re
    c = (cmd or "").strip()
    low = c.lower()
    if re.match(r"^(del|erase|rm|rmdir|rd|remove-item|ri)\b", low) or re.search(r"\brm\s+-", low):
        return "Delete files or folders (this can be permanent)."
    if re.match(r"^(mkdir|md|new-item)\b", low):
        return "Create a new folder."
    if re.match(r"^(move|mv|ren|rename|rename-item|move-item)\b", low):
        return "Move or rename a file or folder."
    if re.match(r"^(copy|cp|xcopy|robocopy|copy-item)\b", low):
        return "Copy a file or folder."
    if "pip install" in low or "pip3 install" in low:
        m = re.search(r"install\s+(.+)", c)
        return f"Install the Python package: {m.group(1).strip()}." if m else "Install a Python package."
    if re.match(r"^(npm|npx|yarn|pnpm)\b", low):
        return "Run a Node/npm package command."
    if low.startswith("git "):
        return f"Run a git command ({c.split()[1] if len(c.split()) > 1 else 'git'})."
    if re.match(r"^(curl|wget|iwr|invoke-webrequest)\b", low):
        return "Download something from the internet."
    if re.match(r"^(taskkill|stop-process|kill|pkill)\b", low):
        return "Force-close a running program."
    if re.match(r"^(shutdown|restart-computer|reboot|logoff)\b", low):
        return "Shut down, restart, or log off the computer."
    if re.match(r"^(reg |reg\.exe|set-itemproperty|new-itemproperty)\b", low):
        return "Change a Windows registry setting."
    return "Run a command in the terminal on your computer."


def _describe_sensitive(name: str, inp: dict) -> tuple[str, str]:
    """Human-readable (action, detail) for an auto-gated sensitive tool."""
    if name == "run_terminal_command":
        cmd = inp.get("command", "")
        return _explain_command(cmd), f"Exact command it will run:\n{cmd}"
    if name == "send_telegram_message":
        msg = inp.get("message") or inp.get("text") or ""
        return "Send a Telegram message", f"Message:\n{msg}"
    return f"Run {name}", json.dumps(inp, default=str)[:500]


def _is_destructive_mcp(name: str) -> bool:
    """True if an MCP tool name looks like it deletes/removes something — so we can
    gate it behind approval even though the tool lives on an external server."""
    short = name.split("__")[-1].lower()
    return any(k in short for k in ("delete", "remove", "unlink", "trash", "rmdir", "destroy", "purge"))


async def _request_approval(action: str, detail: str) -> bool:
    """Emit an approval request to the UI and block until the user responds."""
    approval_id = str(uuid.uuid4())
    bus.create_approval(approval_id)
    await bus.emit({
        "type": "approval_request",
        "approval_id": approval_id,
        "action": action,
        "detail": detail,
    })
    approved = await bus.wait_for_approval(approval_id)
    await bus.emit({"type": "approval_resolved", "approval_id": approval_id, "approved": approved})
    return approved


def _apply_message_cache(messages: list[dict]) -> None:
    """Roll a single cache breakpoint onto the last message (incremental caching).

    In a multi-iteration tool loop the whole prior history is resent every call.
    Caching it means each iteration READS what the previous one wrote (~0.1×
    price) instead of paying full input for the growing transcript. We keep just
    ONE rolling breakpoint here (plus the system one) — well under the 4-max — and
    move it to the newest turn each call so earlier cached prefixes still hit.
    """
    # Clear any prior message-level breakpoints (only the newest should carry one).
    for m in messages:
        content = m.get("content")
        if isinstance(content, list):
            for block in content:
                if isinstance(block, dict):
                    block.pop("cache_control", None)
    if not messages:
        return
    content = messages[-1].get("content")
    if isinstance(content, list) and content and isinstance(content[-1], dict):
        content[-1]["cache_control"] = {"type": "ephemeral"}


def _trim_old_images(messages: list[dict]) -> None:
    """Replace all but the most recent screenshot with a placeholder.

    Claude bills images by pixel area, and every iteration otherwise resends the
    whole history of screenshots. Keeping only the latest keeps token use flat so
    the action budget can be generous without cost blowing up.
    """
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


async def _propose_workflow(data: dict) -> str:
    """Validate + broadcast a candidate workflow for the user to review. Never saves."""
    name = (data.get("name") or "Proposed workflow").strip()[:80]
    raw_steps = data.get("steps") or []
    steps = []
    for s in raw_steps:
        if isinstance(s, str) and s.strip():
            steps.append({"title": s.strip()[:80], "description": s.strip()})
        elif isinstance(s, dict) and s.get("title"):
            steps.append({"title": str(s["title"])[:80], "description": str(s.get("description", ""))})
    if not steps:
        return "A workflow needs at least one step — nothing proposed."
    trigger = (data.get("trigger") or "manual").lower()
    proposal = {"name": name, "steps": steps, "trigger_type": trigger}
    await bus.emit({"type": "workflow_proposal", "proposal": proposal})
    listing = "\n".join(f"  {i+1}. {s['title']}" for i, s in enumerate(steps))
    return (f"Proposed workflow '{name}' ({len(steps)} steps, trigger: {trigger}). Shown to the user to review "
            f"and enable — I cannot enable it myself:\n{listing}")


async def _execute_tool(name: str, input_data: dict) -> str | dict:
    """Dispatch a tool call. Returns str or dict with screenshot_b64."""
    global _last_screenshot_time
    try:
        # ── MCP tools (external servers) ──
        from mcp_client import is_mcp_tool, mcp_manager
        if is_mcp_tool(name):
            # Never let an external tool delete/remove files without asking first.
            if _is_destructive_mcp(name):
                approved = await _request_approval(
                    "Delete or remove something",
                    f"An external tool ({name}) wants to delete/remove:\n"
                    f"{json.dumps(input_data, default=str)[:400]}\n\nThis may be permanent.",
                )
                if not approved:
                    return "Denied by user — nothing was deleted."
            return await mcp_manager.call(name, input_data)

        # ── Explicit approval request from the model ──
        if name == "request_approval":
            approved = await _request_approval(
                input_data.get("action", "Action"), input_data.get("detail", "")
            )
            state = _turn_approvals.get()
            if approved and state is not None:
                state["granted"] = state.get("granted", 0) + 1
            return "APPROVED — you may proceed." if approved else "DENIED — do NOT perform this action."

        # ── Hard gate: sensitive tools require approval before executing ──
        if name in SENSITIVE_TOOLS:
            action, detail = _describe_sensitive(name, input_data)
            approved = await _request_approval(action, detail)
            if not approved:
                return "Action denied by user. Not executed."

        # Cross-platform desktop control (click/type_text/hotkey/scroll/get_screen_state)
        if name in DESKTOP_TOOL_NAMES:
            return await execute_desktop_tool(name, input_data)

        if name == "open_application":
            return _open_application(input_data.get("app", ""))

        if name in ("read_calendar", "read_work_mail", "m365_connect"):
            from tools import m365
            if name == "read_calendar":
                return await m365.read_calendar(input_data.get("day", ""))
            if name == "read_work_mail":
                return await m365.read_mail(int(input_data.get("limit", 10)))
            return await m365.connect(input_data.get("label", "work"))

        if name == "open_url":
            from tools.fast_paths import open_url
            return open_url(input_data.get("url", ""))

        if name == "play_youtube":
            from tools.fast_paths import play_youtube
            return await play_youtube(input_data.get("query", ""))

        if name == "take_screenshot":
            import time
            current_time = time.time()
            if current_time - _last_screenshot_time < 5:
                return "You've taken a screenshot very recently. Please wait a few seconds before trying again."
            _last_screenshot_time = current_time
            from tools.vision import take_screenshot
            result = await take_screenshot()
            if isinstance(result, list) and result:
                b64_data = result[0].get("source", {}).get("data", "")
                if b64_data:
                    desktop.forget_last_shot()
                    return {"text": "Screenshot captured.", "screenshot_b64": b64_data}
            return "Failed to capture screenshot."

        elif name == "read_file":
            from tools.filesystem import read_file
            return await read_file(input_data["path"])

        elif name == "list_directory":
            from tools.filesystem import list_directory
            return await list_directory(input_data["path"])

        elif name == "run_terminal_command":
            from tools.terminal import run_terminal_command
            return await run_terminal_command(input_data["command"])

        elif name == "smart_browser_execute":
            from tools.smart_browser import SmartBrowser, format_results
            sb = SmartBrowser()
            result = await sb.execute(input_data["voice_intent"])
            if result.success:
                formatted = await format_results(result.data, await sb.parse_intent(input_data["voice_intent"]))
                return f"Browser Task Succeeded (method: {result.method}): {formatted}"
            return f"Browser Task Failed: {result.error}"

        elif name == "browser_agent":
            from tools.browser import run_browser_agent
            return await run_browser_agent(input_data["task"], on_step=_browser_step_callback)

        elif name == "create_note":
            from tools.filesystem import create_note
            return await create_note(input_data["title"], input_data["content"])

        elif name == "send_telegram_message":
            from clients.telegram_client import send_telegram_message
            return await send_telegram_message(input_data["text"])

        elif name == "get_weather":
            from tools.web_search import get_weather
            return await get_weather(location=input_data.get("location"))

        elif name == "web_search":
            from tools.web_search import web_search
            return await web_search(input_data["query"])

        elif name == "propose_workflow":
            return await _propose_workflow(input_data)

        elif name == "jarvis_retrieve":
            from tokenjuice import retrieve
            return retrieve(input_data["id"], input_data.get("start"), input_data.get("end"))

        elif name == "read_emails":
            from tools.email import get_emails
            return await get_emails(limit=int(input_data.get("limit", 10)), sender=input_data.get("sender"))

        elif name == "find_contact":
            from tools.contacts import find_contact
            return find_contact(input_data["query"])

        elif name == "list_windows":
            from tools.win_control import list_windows
            return list_windows()

        elif name == "search_past_chats":
            import chat_sessions as _cs
            results = _cs.search(input_data["query"])
            if not results:
                return "No past chats mention that. (Only this conversation and any saved chats are searched.)"
            blocks = []
            for r in results:
                when = (r.get("updated_at") or "")[:10]
                lines = "\n".join(f"    - {s}" for s in r["snippets"])
                blocks.append(f"• Chat \"{r['title']}\" ({when}):\n{lines}")
            return "Found in past chats:\n\n" + "\n\n".join(blocks)

        elif name == "schedule_meeting_reminders":
            from reminders import schedule_meeting_reminders as _smr
            return _smr(input_data.get("meetings", []))

        elif name == "add_task":
            import tasks_store
            t = tasks_store.add_task(
                input_data.get("text", ""),
                category=input_data.get("category", "private"),
                remind_at=input_data.get("remind_at"),
            )
            note = ""
            if t and t.get("remind_at"):
                try:
                    from reminders import schedule_task_reminder
                    schedule_task_reminder(t)
                    from datetime import datetime as _d
                    note = f" — I'll remind you {_d.fromisoformat(t['remind_at']).strftime('%a %d %b %H:%M')}"
                except Exception:
                    pass
            if t:
                try: await bus.emit({"type": "tasks_update"})
                except Exception: pass
            return f"Added to your todo list: {t['text']}{note}" if t else "Nothing to add."

        elif name == "list_tasks":
            import tasks_store
            ts = tasks_store.list_tasks(open_only=True)
            return ("Open tasks:\n" + "\n".join(f"  • {t['text']}" for t in ts)) if ts else "No open tasks right now."

        elif name == "complete_task":
            import tasks_store
            t = tasks_store.complete_task(input_data.get("task", ""))
            if t:
                try: await bus.emit({"type": "tasks_update"})
                except Exception: pass
            return f"Marked done: {t['text']}" if t else "Couldn't find a matching open task."

        elif name == "suggest_tasks":
            from task_suggester import suggest_tasks as _st
            sugs = await _st()
            if not sugs:
                return "No task suggestions right now — nothing new in your meetings, email, or recent chats."
            lines = [f"  • {s['text']}" + (f"  ({s['source']})" if s.get('source') else "") for s in sugs]
            return ("Suggested tasks (present these to the user; add only the ones they approve via add_task):\n"
                    + "\n".join(lines))

        elif name == "spawn_background_task":
            from fleet import get_fleet
            aid = get_fleet().spawn(input_data["task"])
            if aid is None:
                return ("Could not spawn — the fleet is at capacity (too many background agents already "
                        "running). Wait for one to finish, or do this task inline instead.")
            return (f"Spawned background agent {aid}. It's running in parallel now; I'll deliver the result "
                    f"here and on Telegram when it's done. Meanwhile I'm free to keep helping you.")

        elif name == "list_background_tasks":
            from fleet import get_fleet
            return get_fleet().status_text()

        elif name == "ui_focus":
            from tools.win_control import ui_focus
            return ui_focus(input_data.get("window", ""))

        elif name == "ui_inspect":
            from tools.win_control import ui_inspect
            return ui_inspect(input_data.get("window", ""))

        elif name == "ui_click":
            from tools.win_control import ui_click, ref_name
            refusal = await _gate_risky_click(ref_name(input_data.get("target", "")))
            if refusal:
                return refusal
            return ui_click(input_data.get("window", ""), input_data["target"])

        elif name == "ui_type":
            from tools.win_control import ui_type
            return ui_type(input_data.get("window", ""), input_data["text"], input_data.get("target", ""))

        elif name == "read_meetings":
            from tools.meetings import get_meetings
            return await get_meetings(
                limit=int(input_data.get("limit", 5)),
                include_transcript=bool(input_data.get("include_transcript", False)),
            )

        elif name == "file_operation":
            from tools.filesystem import file_operation
            act = input_data.get("action", "")
            src = input_data.get("src", "")
            # Organizing (create folder / move / rename / copy) runs freely.
            # DELETE is the only file action that must be approved first.
            if act == "delete":
                approved = await _request_approval(
                    "Delete a file or folder",
                    f"JARVIS wants to permanently delete:\n{src}\n\nThis can't be undone.",
                )
                if not approved:
                    return "Delete denied by user. The file was NOT deleted."
            return await file_operation(act, src, input_data.get("dst", ""))

        elif name == "set_reminder":
            from tools.scheduler import set_reminder
            ds = input_data.get("delay_seconds")
            return await set_reminder(
                message=input_data["message"],
                delay_seconds=int(ds) if ds is not None else None,
                at=input_data.get("at"),
            )

        elif name == "list_reminders":
            from reminders import list_reminders_text
            return list_reminders_text()

        elif name == "cancel_reminder":
            from reminders import cancel_reminder
            return cancel_reminder(input_data.get("which", ""))

        elif name == "send_private_todo":
            from reminders import send_private_todo_now
            await send_private_todo_now()
            return "Sent your private to-do list to Telegram."

        elif name == "control_app":
            from tools.app_control import control_app
            return await control_app(action=input_data["action"], app_name=input_data.get("app_name"))

        elif name == "type_text":
            from tools.app_control import type_text
            return await type_text(text=input_data["text"], app_name=input_data.get("app_name"))

        elif name == "press_key":
            from tools.app_control import press_key
            return await press_key(key=input_data["key"], modifiers=input_data.get("modifiers"), app_name=input_data.get("app_name"))

        elif name == "smart_click":
            from tools.screen_watcher import smart_click
            refusal = await _gate_risky_click(input_data.get("description", ""))
            if refusal:
                return refusal
            success = await smart_click(description=input_data["description"], confirm=input_data.get("confirm", False))
            return "✅ Clicked element" if success else f"❌ Could not find/click '{input_data['description']}'"

        elif name == "human_scroll":
            from tools.human_mouse import human_scroll
            import pyautogui
            x, y = pyautogui.position()
            human_scroll(x, y, input_data["amount"], input_data["direction"])
            return f"✅ Scrolled {input_data['direction']} {input_data['amount']} steps"

        elif name == "human_right_click":
            from tools.human_mouse import human_right_click
            import pyautogui
            x = input_data.get("x")
            y = input_data.get("y")
            if x is None or y is None:
                x, y = pyautogui.position()
            human_right_click(x, y)
            return f"✅ Right clicked at ({x}, {y})"

        elif name == "watch_for":
            from tools.screen_watcher import watch_for
            watch_for(description=input_data["description"], auto_click=input_data.get("auto_click", False))
            return f"✅ Watching for '{input_data['description']}' in background"

        elif name == "stop_watching":
            from tools.screen_watcher import stop_watching
            stop_watching(input_data.get("description"))
            return "✅ Stopped watching"

        elif name == "save_template":
            from tools.screen_watcher import save_template
            return save_template(name=input_data["name"], x=input_data["x"], y=input_data["y"], w=input_data["w"], h=input_data["h"])

        elif name == "get_active_window_title":
            from tools.app_control import get_active_window_title
            title = await get_active_window_title()
            return f"Active window title: '{title}'" if title else "No active window found"

        elif name == "wait_seconds":
            seconds = min(max(float(input_data.get("seconds", 1)), 0.5), 30)
            await asyncio.sleep(seconds)
            return f"✅ Waited {seconds} seconds"

        elif name == "learn_user_fact":
            learn_fact(input_data["fact"])
            # Mirror into the durable memory tree so it's recalled by relevance later.
            try:
                from memory_tree import remember
                remember(input_data["fact"], kind="fact", source="chat")
            except Exception:
                pass
            return "✅ Fact saved to user profile."

        elif name == "add_user_email_account":
            add_email_account(address=input_data["address"], default=input_data.get("default", False), label=input_data.get("label", ""))
            return f"✅ Email account {input_data['address']} saved to profile."

        elif name == "add_user_contact":
            add_contact(name=input_data["name"], relation=input_data.get("relation", ""), phone=input_data.get("phone", ""), email=input_data.get("email", ""), notes=input_data.get("notes", ""))
            return f"✅ Contact '{input_data['name']}' saved to profile."

        else:
            return f"Unknown tool: {name}"

    except Exception as e:
        log.error(f"Tool '{name}' failed: {e}")
        return f"Tool error: {e}"


# ── Claude Brain ──────────────────────────────────────────────
class ClaudeBrain:
    """
    Drop-in replacement for GeminiBrain.
    Same async generator interface — yields identical event dicts.
    """

    def __init__(self):
        self.client = anthropic.AsyncAnthropic(api_key=cfg.ANTHROPIC_API_KEY)
        self.model = router.pick("agentic")  # main tool-using loop
        self.system_prompt = _build_system_prompt()

    def _build_system_prompt(self):
        return _build_system_prompt()

    async def chat(self, messages: list[dict], on_browser_step=None, source: str = "desktop") -> AsyncGenerator[dict, None]:
        """
        Send messages to Claude and yield events.

        `source` drives cost control: 'telegram'/'worker'/'background' stay on the
        cheap model; 'desktop' escalates to the strong model only for agentic
        requests.

        Yields tool_call / tool_result / text_delta / text_done / usage events.
        """
        import os
        global _browser_step_callback
        _browser_step_callback = on_browser_step

        claude_messages = _convert_messages(messages)
        desktop.new_turn()  # screenshots from earlier turns aren't in claude_messages
        _turn_approvals.set({})
        estop_gen = estop.generation()
        # GUI tasks need many ui_inspect→ui_click→verify cycles; multi-app
        # routines (start-my-day: 2 Teams accounts + calendar + chats + email +
        # HRM) legitimately run long. Env-overridable.
        max_iterations = int(os.getenv("JARVIS_MAX_ITERATIONS", "80"))
        full_text = ""
        timing = {"t0": time.perf_counter(), "api": 0.0, "tools": 0.0, "steps": 0}

        # ── Cost controls ──
        last_user = next((m.get("content") for m in reversed(claude_messages)
                          if m.get("role") == "user" and isinstance(m.get("content"), str)), "") or ""
        model = router.choose(last_user, source)   # cheap by default, strong only when needed
        turn_tokens = {"in": 0, "out": 0, "cache_read": 0, "cache_write": 0}
        turn_cost = 0.0
        MAX_TURN_TOKENS = int(os.getenv("JARVIS_TURN_TOKEN_CAP", "150000"))
        # Multi-app routines (e.g. start-my-day: two Teams accounts + calendar +
        # chats + HRM) legitimately need more than a handful of last-resort shots.
        # UI automation is still preferred (ui_inspect is token-free), but this
        # headroom stops the routine dying mid-way. Env-overridable.
        MAX_SHOTS = int(os.getenv("JARVIS_MAX_SCREENSHOTS", "22"))
        screenshot_count = 0

        def _account(usage, used_model):
            nonlocal turn_cost
            try:
                cr = getattr(usage, "cache_read_input_tokens", 0) or 0
                cw = getattr(usage, "cache_creation_input_tokens", 0) or 0
                turn_tokens["in"] += usage.input_tokens
                turn_tokens["out"] += usage.output_tokens
                turn_tokens["cache_read"] += cr
                turn_tokens["cache_write"] += cw
                turn_cost += router.estimate_cost(used_model, usage.input_tokens, usage.output_tokens, cr, cw)
            except Exception:
                pass

        def _usage_event():
            # Called exactly once per turn, on every exit path → log the task total here.
            log.info(f"⏱ task total {time.perf_counter() - timing['t0']:.2f}s — {timing['steps']} model calls, "
                     f"api {timing['api']:.2f}s, tools {timing['tools']:.2f}s")
            return {"type": "usage", "model": model,
                    "input": turn_tokens["in"], "output": turn_tokens["out"],
                    "cache_read": turn_tokens["cache_read"],
                    "cost_usd": round(turn_cost, 4)}

        # Live date/time so JARVIS can resolve anything time-relative ("today",
        # "tomorrow", "next Thursday", deadlines, when to schedule a reminder).
        # It goes in the VOLATILE block (after the cache breakpoint) so the
        # per-minute change never busts the cached system-prompt prefix.
        from datetime import datetime as _dt_now
        _now_local = _dt_now.now().astimezone()
        volatile = (f"CURRENT DATE & TIME: {_now_local:%A, %d %B %Y, %H:%M} "
                    f"({_now_local.tzname()}). Treat this as 'now' for everything time-relative — "
                    f"today/tomorrow, weekdays like 'next Thursday', deadlines, and when to fire reminders.")

        # Today's schedule, cached when the agenda ran this morning. Answer
        # follow-ups from THIS instead of re-opening Teams (saves tokens/time).
        try:
            from schedule_store import for_prompt as _sched
            _sched_block = _sched()
            if _sched_block:
                volatile += (
                    "\n\nTODAY'S SCHEDULE (you already read this from Teams earlier today). "
                    "For 'what's my next meeting?', 'what's next?', 'what's after X?', 'how long until my "
                    "meeting?' etc., ANSWER FROM THIS LIST compared to the CURRENT DATE & TIME above — do NOT "
                    "re-open Teams or re-read the calendar. Only re-check Teams if this list is empty/missing or "
                    "the user explicitly says to refresh/re-check. The next meeting is the earliest start time "
                    "still after 'now':\n" + _sched_block)
        except Exception:
            pass

        # Per-query lessons (playbook) + relevant memory. These VARY per query, so
        # they go AFTER the cache breakpoint below and never bust the cached prefix.
        try:
            if last_user:
                from playbook import relevant_block
                block = relevant_block(last_user, username=cfg.USERNAME)
                if block:
                    volatile += "\n\n" + block
                try:
                    from memory_tree import relevant_block as memory_block
                    mblock = memory_block(last_user)
                    if mblock:
                        volatile += "\n\n" + mblock
                except Exception:
                    pass
        except Exception:
            pass

        # ── Prompt caching ──
        # The big STABLE prefix (tool schemas + base system prompt) is resent on
        # every tool-loop iteration and every turn. Cache it: cache reads bill at
        # ~0.1×, cutting repeated input cost ~90%. The volatile block sits after
        # the breakpoint so it never invalidates the cache.
        user_texts = [m["content"] for m in claude_messages
                      if m.get("role") == "user" and isinstance(m.get("content"), str)]
        system_for_call = [{"type": "text", "text": _lean_system_prompt(self.system_prompt, user_texts),
                            "cache_control": {"type": "ephemeral"}}]
        if volatile.strip():
            system_for_call.append({"type": "text", "text": volatile.strip()})

        # Built-in tools + any tools exposed by connected MCP servers.
        try:
            from mcp_client import mcp_manager
            active_tools = TOOLS + mcp_manager.tool_defs()
        except Exception:
            active_tools = TOOLS

        # A background agent must NOT spawn more background agents (runaway fan-out).
        # Only the interactive chat can dispatch to the fleet.
        if source == "background":
            active_tools = [t for t in active_tools if t["name"] != "spawn_background_task"]
        if active_tools:
            active_tools = active_tools[:-1] + [{**active_tools[-1], "cache_control": {"type": "ephemeral"}}]

        guard = ToolGuard()   # no-progress circuit breaker for this turn
        halt_reason = ""
        # last tool batch was plain desktop actions -> cheap next step (a simple one-shot
        # GUI command like "play X on youtube" starts cheap right away)
        prev_batch_gui = router.looks_simple_gui(last_user)
        escalated = False        # GUI trouble -> strong model for the rest of the turn
        gui_fail_streak = 0
        trace: list[tuple[str, dict, str]] = []   # (tool, input, status) in issue order, for routines

        # ── Routine replay: a request we've solved before runs its saved steps with
        # no model call per step; the model is called once afterwards to finish. ──
        fresh_request = (claude_messages and claude_messages[-1].get("role") == "user"
                         and claude_messages[-1].get("content") == last_user)
        record_routine = cfg.ROUTINES and source in ("desktop", "telegram") and bool(last_user) and fresh_request
        steps = routines.get(last_user) if record_routine else None
        if steps:
            from tokenjuice import compress as _compress
            uses, results, stop_note = [], [], ""
            for i, st in enumerate(steps):
                if estop.stopped_since(estop_gen):
                    stop_note = "the emergency stop was pressed"
                    break
                tid = f"toolu_replay_{i}_{uuid.uuid4().hex[:8]}"
                yield {"type": "tool_call", "tool": st["tool"], "input": st["input"]}
                res = await run_tool(st["tool"], lambda st=st: _execute_tool(st["tool"], st["input"]))
                res_str = res if isinstance(res, str) else json.dumps(res, default=str)
                yield {"type": "tool_result", "tool": st["tool"], "result": res_str, "screenshot_b64": None}
                status = classify_error(res_str)
                uses.append({"type": "tool_use", "id": tid, "name": st["tool"], "input": st["input"]})
                results.append({"type": "tool_result", "tool_use_id": tid,
                                "content": [{"type": "text", "text": _compress(st["tool"], res_str)}]})
                trace.append((st["tool"], st["input"], status))
                if status != "ok":
                    stop_note = f"step {i + 1} ({st['tool']}) failed: {res_str[:200]}"
                    routines.drop(last_user)  # stale — re-recorded from this turn if it ends well
                    break
            if uses:
                log.info(f"routine replay: {len(uses)}/{len(steps)} steps" + (f", stopped: {stop_note}" if stop_note else ""))
                note = (f"[JARVIS replayed the saved routine for this request: {len(uses)}/{len(steps)} steps ran"
                        + (f"; it stopped because {stop_note}. Continue the task from here"
                           if stop_note else ". Check the results above")
                        + " — do NOT redo steps that already succeeded — then give the user the final answer.]")
                claude_messages.append({"role": "assistant", "content": uses})
                claude_messages.append({"role": "user", "content": results + [{"type": "text", "text": note}]})

        for step in range(max_iterations):
            if estop.stopped_since(estop_gen):
                yield _usage_event()
                yield {"type": "text_done", "text": estop.STOPPED_MSG}
                return
            # Per-run token budget — stop before another expensive call.
            if turn_tokens["in"] + turn_tokens["out"] > MAX_TURN_TOKENS:
                halt_reason = f"token budget reached (~{turn_tokens['in'] + turn_tokens['out']} tokens)"
                break

            text_parts: list[str] = []
            tool_uses: list[Any] = []

            # Keep only the most recent screenshot in history — Claude bills images
            # by area, so without this a long GUI task resends every screenshot each
            # turn and cost explodes. This is what makes a larger action budget safe.
            _trim_old_images(claude_messages)
            # Steps get slower as history grows; stale screen dumps are pure dead weight.
            if (n := _compact_stale_outputs(claude_messages)):
                log.info(f"compacted {n} stale tool outputs")
            # Cache the growing transcript so each loop iteration reads it (~0.1×)
            # instead of paying full input for the whole history every time.
            _apply_message_cache(claude_messages)

            step_model = _pick_step_model(model, prev_batch_gui, escalated)
            t_api = time.perf_counter()

            # Anything issued after request_approval in the same reply must wait for the answer.
            approval_seen = False
            after_approval: set[str] = set()

            async def _run(tu):
                nonlocal screenshot_count
                if estop.stopped_since(estop_gen):
                    return tu, estop.STOPPED_MSG
                if tu.id in after_approval:
                    return tu, ("Not executed: it was issued in the same turn as request_approval. Wait for the "
                                "approval result, then issue it again if approved.")
                # Screenshot budget — vision tokens are the priciest. Cap per turn.
                if tu.name in ("get_screen_state", "take_screenshot"):
                    if screenshot_count >= MAX_SHOTS:
                        return tu, ("📷 Screenshot budget reached for this task. Rely on what you've already "
                                    "seen, use text tools (ui_inspect / read_file / web_search), or hand back to the user.")
                    screenshot_count += 1
                t_tool = time.perf_counter()

                async def _exec():
                    # Re-check AFTER the desktop lock is acquired: a queued action must not
                    # fire once the emergency stop has been pressed while it waited.
                    if estop.stopped_since(estop_gen):
                        return estop.STOPPED_MSG
                    return await _execute_tool(tu.name, tu.input)
                res = await run_tool(tu.name, _exec)
                log.info(f"⏱ step {step} tool {tu.name} {(time.perf_counter() - t_tool) * 1000:.0f}ms")
                return tu, res

            # ── Execute tools — in PARALLEL across lanes, starting EARLY ──
            # Each tool starts the moment its tool_use block finishes streaming, while
            # the model is still writing the next ones (a click runs while the type +
            # Enter that follow it are being generated). API/text tools fan out;
            # desktop tools serialize behind the shared desktop lock in issue order
            # (one physical screen). Results are reassembled in issue order after.
            started: dict[str, asyncio.Future] = {}

            def _start(tu):
                nonlocal approval_seen
                if approval_seen:
                    after_approval.add(tu.id)
                approval_seen = approval_seen or tu.name == "request_approval"
                started[tu.id] = asyncio.ensure_future(_run(tu))
                return {"type": "tool_call", "tool": tu.name, "input": tu.input}

            # Stream tokens so the UI types the answer out cinematically.
            try:
                async with self.client.messages.stream(
                    model=step_model,
                    max_tokens=cfg.CLAUDE_MAX_TOKENS,
                    system=system_for_call,
                    tools=active_tools,
                    messages=claude_messages,
                ) as stream:
                    async for event in stream:
                        if event.type == "text":
                            text_parts.append(event.text)
                            yield {"type": "text_delta", "text": event.text}
                        elif event.type == "content_block_stop" and event.content_block.type == "tool_use":
                            yield _start(event.content_block)
                    response = await stream.get_final_message()
            except Exception:
                if started:
                    raise  # tools already ran — re-requesting would run them twice
                # Fallback to non-streaming if streaming isn't available.
                response = await self.client.messages.create(
                    model=step_model, max_tokens=cfg.CLAUDE_MAX_TOKENS,
                    system=system_for_call, tools=active_tools, messages=claude_messages,
                )
                for block in response.content:
                    if block.type == "text":
                        text_parts.append(block.text)
                        yield {"type": "text_delta", "text": block.text}

            # Account tokens (incl. cache reads/writes) for the budget + cost display.
            _account(getattr(response, "usage", None), step_model)
            api_s = time.perf_counter() - t_api
            timing["api"] += api_s
            timing["steps"] += 1
            log.info(f"⏱ step {step} model={step_model} api={api_s * 1000:.0f}ms"
                     + (f" ({len(started)} tool(s) started early)" if started else ""))

            for block in response.content:
                if block.type == "tool_use":
                    tool_uses.append(block)

            full_text = "".join(text_parts)

            if not tool_uses:
                if record_routine:
                    routines.maybe_save(last_user, trace)
                yield _usage_event()
                yield {"type": "text_done", "text": full_text}
                return

            # Add assistant turn
            claude_messages.append({"role": "assistant", "content": response.content})

            # Non-streaming path (or a block the stream didn't surface): start the rest now.
            for tool_use in tool_uses:
                if tool_use.id not in started:
                    yield _start(tool_use)

            blocks_by_id: dict[str, dict] = {}
            traced: dict[str, tuple[dict, str]] = {}
            t_batch = time.perf_counter()  # wall time spent waiting on tools after the reply ended
            tasks = [started[tu.id] for tu in tool_uses]
            for fut in asyncio.as_completed(tasks):
                tool_use, result = await fut

                screenshot_b64 = None
                if isinstance(result, dict) and "screenshot_b64" in result:
                    screenshot_b64 = result["screenshot_b64"]
                    result_str = result["text"]
                else:
                    result_str = result if isinstance(result, str) else json.dumps(result, default=str)

                yield {"type": "tool_result", "tool": tool_use.name, "result": result_str, "screenshot_b64": screenshot_b64}

                # Compress big outputs before feeding them back to the model
                # (recoverable via jarvis_retrieve). Skip the retrieve tool itself.
                if tool_use.name != "jarvis_retrieve":
                    try:
                        from tokenjuice import compress as _compress
                        result_str = _compress(tool_use.name, result_str)
                    except Exception:
                        pass

                # Self-healing: react to repeated identical failures.
                decision = guard.observe(tool_use.name, tool_use.input, result_str)
                if decision["action"] == "nudge":
                    result_str = result_str + "\n" + decision["message"]
                elif decision["action"] == "halt":
                    halt_reason = decision["message"]

                rec_input = tool_use.input
                if tool_use.name in ("ui_click", "ui_type") and str(rec_input.get("target", "")).startswith("#"):
                    from tools.win_control import ref_name  # record the name: refs are only valid until the next inspect
                    rec_input = {**rec_input, "target": ref_name(rec_input["target"])}
                traced[tool_use.id] = (rec_input, decision["status"])

                # Cheap-loop escalation: repeated GUI failures or a guard nudge.
                if tool_use.name in GUI_STEP_TOOLS:
                    gui_fail_streak = 0 if decision["status"] == "ok" else gui_fail_streak + 1
                if not escalated and (decision["action"] == "nudge"
                                      or gui_fail_streak >= cfg.GUI_ESCALATE_AFTER):
                    escalated = True
                    why = "a ToolGuard nudge" if decision["action"] == "nudge" else f"{gui_fail_streak} GUI failures"
                    log.info(f"escalating to {router.pick('agentic')} after {why}")

                content: list[dict] = [{"type": "text", "text": result_str}]
                if screenshot_b64:
                    content.append({
                        "type": "image",
                        "source": {"type": "base64", "media_type": capture.media_type(screenshot_b64), "data": screenshot_b64},
                    })
                blocks_by_id[tool_use.id] = {
                    "type": "tool_result",
                    "tool_use_id": tool_use.id,
                    "content": content,
                }

            prev_batch_gui = all(tu.name in GUI_STEP_TOOLS for tu in tool_uses)
            trace.extend((tu.name, *traced[tu.id]) for tu in tool_uses)
            timing["tools"] += time.perf_counter() - t_batch

            # Reassemble in the order Claude issued the calls.
            tool_results = [blocks_by_id[tu.id] for tu in tool_uses]
            claude_messages.append({"role": "user", "content": tool_results})

            # Circuit breaker tripped — stop looping on a broken action.
            if halt_reason:
                break

        # Ran out of iterations (or the circuit breaker halted). Ask the model ONCE
        # (no tools) for a real hand-back so the user knows what happened and what's
        # needed — this is the "tell me when you're stuck" path.
        handoff = ""
        try:
            stop_note = (f"A tool kept failing: {halt_reason} STOP taking actions now."
                         if halt_reason
                         else "You've reached the action limit without finishing this task. STOP taking actions now.")
            claude_messages.append({"role": "user", "content": (
                stop_note + " Write a short, plain hand-back to the user (no tool calls): (1) what you were "
                "trying to do, (2) how far you got, (3) what blocked you, and (4) exactly what you need from "
                "them to continue — or offer that they do it once while you watch in Shadow Mode.")})
            resp = await self.client.messages.create(
                model=router.pick("summarize"), max_tokens=600, system=system_for_call, messages=claude_messages,
            )
            _account(getattr(resp, "usage", None), router.pick("summarize"))
            handoff = "".join(b.text for b in resp.content if b.type == "text").strip()
        except Exception:
            handoff = ""

        yield _usage_event()
        yield {"type": "text_done", "text": handoff or full_text or (
            "I couldn't finish this and got stuck partway. Tell me the exact step I missed, "
            "or do it once while I watch in Shadow Mode and I'll take over next time.")}


def _convert_messages(messages: list[dict]) -> list[dict]:
    """Convert internal message format to Claude messages format."""
    result = []
    for msg in messages:
        role = msg.get("role")
        if role not in ("user", "assistant"):
            continue
        content = msg.get("content", "")
        if isinstance(content, str) and content:
            result.append({"role": role, "content": content})
    return result
