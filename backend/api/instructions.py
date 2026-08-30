"""
JARVIS — Custom instructions API.

Lets the user read and edit the free-text instructions that get appended to the
system prompt (Settings → Fine-tune JARVIS).
"""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from instructions import get_custom_instructions, set_custom_instructions, PLACEHOLDER

router = APIRouter(tags=["instructions"])


class InstructionsBody(BaseModel):
    text: str


@router.get("/instructions")
async def read_instructions():
    return {"text": get_custom_instructions(), "placeholder": PLACEHOLDER}


@router.put("/instructions")
async def write_instructions(body: InstructionsBody):
    set_custom_instructions(body.text)
    return {"ok": True}
