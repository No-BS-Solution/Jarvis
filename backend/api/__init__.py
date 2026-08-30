"""JARVIS Worker OS — REST API routers."""

from fastapi import APIRouter

from .workers import router as workers_router
from .workflows import router as workflows_router
from .runs import router as runs_router
from .apprentice import router as apprentice_router
from .notes import router as notes_router
from .meetings import router as meetings_router
from .email_accounts import router as email_router
from .fleet import router as fleet_router
from .chats import router as chats_router
from .tasks import router as tasks_router
from .instructions import router as instructions_router
from .skills import router as skills_router
from .backup import router as backup_router

# Aggregate router mounted by main.py
api_router = APIRouter(prefix="/api")
api_router.include_router(workers_router)
api_router.include_router(workflows_router)
api_router.include_router(runs_router)
api_router.include_router(apprentice_router)
api_router.include_router(notes_router)
api_router.include_router(meetings_router)
api_router.include_router(email_router)
api_router.include_router(fleet_router)
api_router.include_router(chats_router)
api_router.include_router(tasks_router)
api_router.include_router(instructions_router)
api_router.include_router(skills_router)
api_router.include_router(backup_router)

__all__ = ["api_router"]
