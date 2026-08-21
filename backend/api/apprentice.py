"""
JARVIS — Apprentice API

Exposes the single apprentice, the onboarding interview (Q&A up front), and the
saved answers. Answers are stored on the user profile as facts so the brain
picks them up in its system prompt.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter
from pydantic import BaseModel
from sqlmodel import select

from db.database import session_scope
from db.models import Worker
from user_profile import get_profile, update_profile, learn_fact
from ._serialize import worker_dict

log = logging.getLogger("jarvis.api.apprentice")
router = APIRouter(tags=["apprentice"])

INTERVIEW_QUESTIONS = [
    {"id": "role", "q": "What's your role and your main responsibilities?"},
    {"id": "tools", "q": "Which apps do you use every day? (e.g. Teams, Chrome, Claude, Figma, email)"},
    {"id": "handoff", "q": "Which recurring tasks eat your time that you'd hand to me first?"},
    {"id": "tone", "q": "How should your messages and emails sound? (formal, friendly, brief…)"},
    {"id": "people", "q": "Who do you communicate with most — your team, specific clients?"},
    {"id": "meetings", "q": "When are your meetings, and where should meeting notes & action plans go?"},
    {"id": "neverdo", "q": "What should I NEVER do without asking you first?"},
    {"id": "extra", "q": "Anything else I should know about how you like to work?"},
]


class InterviewSubmit(BaseModel):
    answers: dict  # {question_id: answer_text}


@router.get("/apprentice")
async def get_apprentice():
    with session_scope() as s:
        row = s.exec(select(Worker)).first()
        appr_dict = worker_dict(row) if row else None  # serialize while bound
    profile = get_profile()
    appr = profile.get("apprentice", {}) if isinstance(profile, dict) else {}
    return {
        "apprentice": appr_dict,
        "interview_done": bool(appr.get("interview_done")),
        "questions": INTERVIEW_QUESTIONS,
        "answers": appr.get("answers", {}),
    }


@router.post("/apprentice/interview")
async def submit_interview(body: InterviewSubmit):
    # Persist structured answers on the profile…
    update_profile({"apprentice": {"interview_done": True, "answers": body.answers}})
    # …and mirror the meaningful ones as facts the brain will read in its prompt.
    qmap = {q["id"]: q["q"] for q in INTERVIEW_QUESTIONS}
    for qid, ans in body.answers.items():
        if ans and str(ans).strip():
            learn_fact(f"{qmap.get(qid, qid)} → {ans}", source="interview")
    log.info("🎓 Apprentice interview saved")
    return {"ok": True, "interview_done": True}
