"""
JARVIS — Claude Brain

Drop-in replacement for gemini.py.
Same interface: ClaudeBrain.chat() yields the same event dicts.
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, AsyncGenerator

import anthropic

from config import cfg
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
        "description": "Capture the current screen. Returns a base64-encoded PNG image. Use this when you need to see what's on the user's screen.",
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
            "Set a delayed reminder. After the specified number of seconds, "
            "a Telegram notification will be sent to the user. "
            "Use this when the user says 'remind me in X minutes/hours'."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "delay_seconds": {"type": "integer", "description": "Delay in seconds before sending the reminder."},
                "message": {"type": "string", "description": "The reminder message text the user will receive."},
            },
            "required": ["delay_seconds", "message"],
        },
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
]


# ── System Prompt ─────────────────────────────────────────────
def _build_system_prompt() -> str:
    prefs = get_preferences()
    prefs_block = get_preferences_for_prompt()
    profile_block = get_profile_for_prompt()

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

    return (
        f"You are JARVIS, a personal AI assistant. You are direct, precise, and efficient.\n"
        f"Keep responses concise — you are speaking aloud, not writing an essay.\n"
        f"Never explain what you're about to do. Just do it.\n\n"
        f"CURRENT USER: {cfg.USERNAME}\n"
        f"LOCATION: {cfg.LOCATION} (lat {cfg.LATITUDE}, lon {cfg.LONGITUDE})\n"
        f"Use this location as default for weather, nearby places, directions, etc.\n\n"
        f"{prefs_block}\n\n"
        f"{profile_block}\n\n"
        f"LANGUAGE:\n"
        f"You understand English, Serbian (srpski), and Slovenian (slovenščina).\n"
        f"DEFAULT to {default_lang} unless the user's message is clearly in another supported language.\n"
        f"If the user writes/speaks in Serbian, respond in Serbian. Same for Slovenian.\n\n"
        f"SMART TOOL ROUTING — THINK BEFORE USING THE BROWSER:\n"
        f"  1. YOUR OWN KNOWLEDGE (no tool): facts, math, conversions, advice, recipes → just answer.\n"
        f"  2. get_weather: ANY weather/temperature/forecast question. NEVER use browser for weather.\n"
        f"  3. web_search: quick facts, addresses, opening hours, news, phone numbers.\n"
        f"  4. browser_agent: interactive tasks (forms, clicking, booking, Gmail, Google Calendar).\n"
        f"  5. control_app: open/close/focus desktop apps. Use action='search' first if unsure of exact app name.\n\n"
        f"EMAIL & CALENDAR:\n"
        f"For email, use: {prefs.get('email_app', 'gmail')}. For calendar: {prefs.get('calendar_app', 'google_calendar')}.\n"
        f"Web services → browser_agent. Native apps → control_app.\n\n"
        f"{notes_instructions}\n"
        f"DESKTOP APP AUTOMATION:\n"
        f"  - control_app: open, close, focus, minimize, maximize apps. action='search' finds installed apps by partial name.\n"
        f"  - type_text: type/paste text into any focused app\n"
        f"  - press_key: press keys or shortcuts\n"
        f"  - take_screenshot: see what's on screen\n"
        f"  - smart_click: find and click any UI element by describing it\n"
        f"  - human_scroll: natural scrolling\n"
        f"  - watch_for: background watcher that clicks elements when they appear\n\n"
        f"WORKFLOW — 'Open X and write/do Y':\n"
        f"  1. control_app(action='open', app_name='AppName')\n"
        f"  2. Navigate to the right input field\n"
        f"  3. type_text(text='the text...')\n"
        f"  4. press_key to submit\n"
        f"  5. take_screenshot() to verify\n\n"
        f"TELEGRAM & REMINDERS:\n"
        f"  - send_telegram_message: instant message to user\n"
        f"  - set_reminder: delayed notification ('remind me in X minutes' → delay_seconds)\n"
        f"  - NEVER use send_telegram_message for reminders — that sends IMMEDIATELY.\n\n"
        f"SCREEN & VISION:\n"
        f"You can SEE the user's screen. NEVER say you can't see it.\n"
        f"There is a 5-second cooldown between screenshots.\n"
    )


# ── Cooldown for Screenshot Tool ──────────────────────────────
_last_screenshot_time = 0
_browser_step_callback = None


async def _execute_tool(name: str, input_data: dict) -> str | dict:
    """Dispatch a tool call. Returns str or dict with screenshot_b64."""
    global _last_screenshot_time
    try:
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

        elif name == "set_reminder":
            from tools.scheduler import set_reminder
            return await set_reminder(delay_seconds=int(input_data["delay_seconds"]), message=input_data["message"])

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
        self.model = cfg.CLAUDE_MODEL
        self.system_prompt = _build_system_prompt()

    def _build_system_prompt(self):
        return _build_system_prompt()

    async def chat(self, messages: list[dict], on_browser_step=None) -> AsyncGenerator[dict, None]:
        """
        Send messages to Claude and yield events.

        Yields:
            {"type": "tool_call",   "tool": str, "input": dict}
            {"type": "tool_result", "tool": str, "result": Any, "screenshot_b64": str|None}
            {"type": "text_delta",  "text": str}
            {"type": "text_done",   "text": str}
        """
        global _browser_step_callback
        _browser_step_callback = on_browser_step

        claude_messages = _convert_messages(messages)
        max_iterations = 15
        full_text = ""

        for _ in range(max_iterations):
            response = await self.client.messages.create(
                model=self.model,
                max_tokens=cfg.CLAUDE_MAX_TOKENS,
                system=self.system_prompt,
                tools=TOOLS,
                messages=claude_messages,
            )

            text_parts: list[str] = []
            tool_uses: list[Any] = []

            for block in response.content:
                if block.type == "text":
                    text_parts.append(block.text)
                    yield {"type": "text_delta", "text": block.text}
                elif block.type == "tool_use":
                    tool_uses.append(block)

            full_text = "".join(text_parts)

            if response.stop_reason == "end_turn" or not tool_uses:
                yield {"type": "text_done", "text": full_text}
                return

            # Add assistant turn
            claude_messages.append({"role": "assistant", "content": response.content})

            # Execute tools and collect results
            tool_results = []
            for tool_use in tool_uses:
                yield {"type": "tool_call", "tool": tool_use.name, "input": tool_use.input}

                result = await _execute_tool(tool_use.name, tool_use.input)

                screenshot_b64 = None
                if isinstance(result, dict) and "screenshot_b64" in result:
                    screenshot_b64 = result["screenshot_b64"]
                    result_str = result["text"]
                else:
                    result_str = result if isinstance(result, str) else json.dumps(result, default=str)

                yield {"type": "tool_result", "tool": tool_use.name, "result": result_str, "screenshot_b64": screenshot_b64}

                # Build tool result content block
                content: list[dict] = [{"type": "text", "text": result_str}]
                if screenshot_b64:
                    content.append({
                        "type": "image",
                        "source": {"type": "base64", "media_type": "image/png", "data": screenshot_b64},
                    })

                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": tool_use.id,
                    "content": content,
                })

            claude_messages.append({"role": "user", "content": tool_results})

        yield {"type": "text_done", "text": full_text or "I ran into a loop processing tools. Here's what I found so far."}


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
