"""
JARVIS — Skills (editable system-prompt blocks) API.

Lets the user view, edit and reset the built-in behavioural skill instructions
(agenda, start-day, email, auth walls, UI automation, …) from Settings → Skills.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from skills_registry import list_skills, set_skill, reset_skill, SKILLS

router = APIRouter(tags=["skills"])


class SkillBody(BaseModel):
    text: str


@router.get("/skills")
async def get_skills():
    return {"skills": list_skills()}


@router.put("/skills/{key}")
async def update_skill(key: str, body: SkillBody):
    if key not in SKILLS:
        raise HTTPException(404, "Unknown skill")
    set_skill(key, body.text)
    return {"ok": True}


@router.post("/skills/{key}/reset")
async def reset_one(key: str):
    if key not in SKILLS:
        raise HTTPException(404, "Unknown skill")
    reset_skill(key)
    return {"ok": True}
