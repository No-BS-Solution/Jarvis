"""
JARVIS Worker OS — Natural-language Workflow Parser

Turns a free-text description of a job ("check the support inbox, look up order
status, reply with a template") into a structured list of workflow steps using
Claude. Falls back to a naive line/sentence split if the model is unavailable.
"""

from __future__ import annotations

import json
import logging

import anthropic

from config import cfg
from .teaching import _parse_steps  # reuse the tolerant JSON extractor

log = logging.getLogger("jarvis.parser")

_SYSTEM = (
    "You convert a natural-language description of a recurring task into a clean, ordered workflow. "
    "Return ONLY a JSON array of steps, each: "
    '{"id": "step-1", "title": "short imperative title", "description": "what the worker should do", '
    '"expected_outcome": "how to know the step succeeded"}. '
    "Keep steps concrete and independently executable. No markdown, no prose."
)


async def parse_workflow_description(description: str) -> list[dict]:
    description = (description or "").strip()
    if not description:
        return []

    try:
        client = anthropic.AsyncAnthropic(api_key=cfg.ANTHROPIC_API_KEY)
        resp = await client.messages.create(
            model=cfg.CLAUDE_MODEL,
            max_tokens=2048,
            system=_SYSTEM,
            messages=[{"role": "user", "content": f"Task description:\n{description}"}],
        )
        text = "".join(b.text for b in resp.content if b.type == "text").strip()
        steps = _parse_steps(text)
        if steps:
            return steps
    except Exception as e:
        log.error(f"NL workflow parse failed: {e}")

    return _fallback(description)


def _fallback(description: str) -> list[dict]:
    """Naive split when the model isn't available."""
    import re

    parts = [p.strip() for p in re.split(r"[\n.;]|(?:,\s*(?:then|and)\s+)", description) if p and p.strip()]
    steps = []
    for i, p in enumerate(parts):
        title = p[:60]
        steps.append({
            "id": f"step-{i+1}",
            "title": title[0].upper() + title[1:] if title else f"Step {i+1}",
            "description": p,
            "expected_outcome": "",
        })
    return steps or [{"id": "step-1", "title": description[:60], "description": description, "expected_outcome": ""}]
