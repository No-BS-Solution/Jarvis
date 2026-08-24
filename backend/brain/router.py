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


def fallback_chain(hint: str = "agentic") -> list[str]:
    """Preferred model then safe fallbacks (dedup, order-preserving)."""
    chain = [pick(hint), cfg.CLAUDE_MODEL, SONNET, HAIKU]
    seen, out = set(), []
    for m in chain:
        if m and m not in seen:
            seen.add(m)
            out.append(m)
    return out
