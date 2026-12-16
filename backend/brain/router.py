"""
JARVIS — Model router

Pick the right Claude model per task instead of always using one. Cheap internal
work (summaries, classification, quick hand-backs) goes to Haiku; the main
agentic loop uses Sonnet; heavy reasoning can use Opus. This is the cost lever
recommended by openhuman's routing design, adapted to the Claude family.

Every tier is env-overridable (e.g. CLAUDE_MODEL_FAST=…) and falls back to the
default model, so a bad/unknown id never breaks a call.
"""

from __future__ import annotations

import os
import re

from config import cfg

# Exact Claude model ids.
OPUS = "claude-opus-4-8"
SONNET = "claude-sonnet-4-6"
HAIKU = "claude-haiku-4-5-20251001"

# hint -> default model. Override any with CLAUDE_MODEL_<HINT> in .env.
_TIERS = {
    "reasoning": OPUS,      # hard multi-step reasoning / planning
    "agentic": SONNET,     # the main tool-using chat loop
    "chat": SONNET,        # conversational
    "vision": SONNET,      # screen understanding (vision-capable)
    "coding": SONNET,
    "gui_step": HAIKU,     # one simple desktop step (click/type/screenshot) in a GUI loop
    "fast": HAIKU,         # quick, low-stakes
    "classify": HAIKU,     # routing / labelling
    "summarize": HAIKU,    # summaries / hand-backs
    "burst": HAIKU,        # high-fanout cheap workers
}


def pick(hint: str = "agentic") -> str:
    """Return the model id for a hint. Env override wins; default is cfg.CLAUDE_MODEL."""
    h = (hint or "agentic").lower()
    env = os.getenv(f"CLAUDE_MODEL_{h.upper()}")
    if env:
        return env
    # 'agentic'/'chat' honour the user's configured default model.
    if h in ("agentic", "chat"):
        return cfg.CLAUDE_MODEL
    return _TIERS.get(h, cfg.CLAUDE_MODEL)


CHEAP = HAIKU               # everyday chat / simple Q&A / Telegram / background
SMART = None                # resolved lazily to the configured default (Sonnet)

# Signals that a request is "agentic" (needs the stronger model): desktop control,
# research, email, multi-step. Everything else stays on the cheap model.
_AGENTIC_HINTS = (
    "research", "find ", "compare", "price", "buy", "cheap", "shop", "where to",
    "open ", "click", "type ", "figma", "teams", "outlook", "gmail", "email",
    "inbox", "screenshot", "book ", "fill ", "workflow", "calendar", "meeting",
    "desktop", "install", "download", "navigate", "look at", "check my",
    "summari", "organi", "schedule", "reply", "send ", "draft",
)


def looks_agentic(text: str) -> bool:
    t = (text or "").lower()
    if len(t) > 240:
        return True
    return any(h in t for h in _AGENTIC_HINTS)


_SIMPLE_GUI = re.compile(r"^\s*(please\s+)?(play|open|launch|start|pause|resume|stop|close|put on|go to|show me)\b", re.I)
_NOT_SIMPLE = re.compile(r"\b(send|e-?mail|mail|reply|message|buy|order|pay|delete|post|research|compare|"
                         r"summari[sz]e|find out|and then|schedule|calendar|meeting|my day|agenda)\b", re.I)


def looks_simple_gui(text: str) -> bool:
    """A short one-shot desktop command ('play X on youtube', 'open spotify') that the cheap
    gui_step model can drive from the first step; anything outward-facing or multi-part isn't."""
    t = (text or "").strip()
    return len(t) <= 80 and bool(_SIMPLE_GUI.match(t)) and not _NOT_SIMPLE.search(t)


def choose(text: str, source: str = "desktop") -> str:
    """Pick a model for a user turn — cheap by default, strong only when needed.

    Telegram + background stay cheap; the desktop app escalates to the strong
    model for agentic requests. Env override: CLAUDE_MODEL forces the strong tier;
    JARVIS_FORCE_CHEAP=1 keeps everything on Haiku.
    """
    import os
    if os.getenv("JARVIS_FORCE_CHEAP") == "1":
        return CHEAP
    if source in ("telegram", "background", "worker"):
        return CHEAP
    return cfg.CLAUDE_MODEL if looks_agentic(text) else CHEAP


# Approx Claude pricing (USD per 1M tokens): (input, output).
PRICING = {
    OPUS: (15.0, 75.0),
    SONNET: (3.0, 15.0),
    HAIKU: (0.80, 4.0),
}


def estimate_cost(model: str, input_tokens: int, output_tokens: int,
                  cache_read: int = 0, cache_write: int = 0) -> float:
    """Estimate $ cost. Cached reads bill ~0.1×, cache writes ~1.25× of input price."""
    pin, pout = PRICING.get(model, PRICING[SONNET])
    return round(
        input_tokens / 1e6 * pin
        + output_tokens / 1e6 * pout
        + cache_read / 1e6 * pin * 0.1
        + cache_write / 1e6 * pin * 1.25,
        4,
    )


def fallback_chain(hint: str = "agentic") -> list[str]:
    """Preferred model then safe fallbacks (dedup, order-preserving)."""
    chain = [pick(hint), cfg.CLAUDE_MODEL, SONNET, HAIKU]
    seen, out = set(), []
    for m in chain:
        if m and m not in seen:
            seen.add(m)
            out.append(m)
    return out
