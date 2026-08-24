"""
JARVIS Worker OS — Database Models

SQLModel tables backing the worker/workflow system. All timestamps are UTC.
Complex fields (steps, trigger config, run log) are stored as JSON strings so
the schema stays flat and portable across SQLite.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional
from uuid import uuid4

from sqlmodel import Field, SQLModel


def _uid() -> str:
    return str(uuid4())


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Worker(SQLModel, table=True):
    """An autonomous worker — owns a Claude session, a tool registry and a state machine."""

    id: str = Field(default_factory=_uid, primary_key=True)
    name: str
    role_description: str = ""
    status: str = "idle"  # idle | running | paused | error
    avatar_color: str = "amber"  # one of the 6 preset color keys
    created_at: datetime = Field(default_factory=_utcnow)
    current_run_id: Optional[str] = None


class Workflow(SQLModel, table=True):
    """A named sequence of steps a worker executes, plus its trigger config."""

    id: str = Field(default_factory=_uid, primary_key=True)
    worker_id: str = Field(foreign_key="worker.id", index=True)
    name: str = "Workflow"
    trigger_type: str = "manual"  # manual | once | daily | weekly | continuous
    trigger_config: str = "{}"     # JSON: {hour, minute, days, interval_minutes, run_at}
    steps: str = "[]"              # JSON array of step dicts {id, title, description, expected_outcome}
    created_at: datetime = Field(default_factory=_utcnow)
    updated_at: datetime = Field(default_factory=_utcnow)


class WorkflowRun(SQLModel, table=True):
    """A single execution of a workflow, with live status and an append-only log."""

    id: str = Field(default_factory=_uid, primary_key=True)
    workflow_id: str = Field(foreign_key="workflow.id", index=True)
    worker_id: str = Field(index=True)
    status: str = "pending"  # pending | running | success | error | paused
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    current_step_index: int = 0
    error_message: Optional[str] = None
    log: str = "[]"  # JSON array of log entries {ts, level, message, step_index}
    # Resume point: {"step_index": N, "context_lines": [...]} persisted after each
    # step so a run survives a restart and continues where it left off.
    checkpoint_state: str = "{}"


class Meeting(SQLModel, table=True):
    """A meeting captured natively by Jarvis (audio → Whisper → Claude extraction)."""

    id: str = Field(default_factory=_uid, primary_key=True)
    title: str = "Meeting"
    started_at: Optional[datetime] = None
    ended_at: Optional[datetime] = None
    platform: str = "local"
    transcript: str = ""
    summary: str = ""
    action_items: str = ""  # JSON list of strings
    status: str = "done"  # recording | done | error
    created_at: datetime = Field(default_factory=_utcnow)


class Credential(SQLModel, table=True):
    """Per-worker, per-app encrypted credentials. Values never stored in plaintext."""

    id: str = Field(default_factory=_uid, primary_key=True)
    worker_id: str = Field(foreign_key="worker.id", index=True)
    app_name: str
    encrypted_data: bytes  # Fernet-encrypted JSON of {username, password, ...}
    created_at: datetime = Field(default_factory=_utcnow)


class EmailAccount(SQLModel, table=True):
    """A user mailbox JARVIS can read over IMAP. The password is Fernet-encrypted
    (never stored or returned in plaintext). Managed from Settings."""

    id: str = Field(default_factory=_uid, primary_key=True)
    label: str = "Email"                 # friendly name shown in the UI
    host: str = "imap.gmail.com"
    username: str                        # the email address / IMAP login
    encrypted_password: bytes            # Fernet-encrypted app password
    active: bool = True                  # include in reads when true
    created_at: datetime = Field(default_factory=_utcnow)


class Memory(SQLModel, table=True):
    """A durable memory in JARVIS's knowledge tree — a fact about the user/world,
    an entity (person/project/app), an episode (something that happened during a
    run), or an auto-fetched summary (recent email/meetings). Retrieved by
    keyword + recency relevance so only a few pertinent memories hit the prompt.
    Designed so a semantic (embedding) index can be added later without a rewrite."""

    id: str = Field(default_factory=_uid, primary_key=True)
    kind: str = "fact"          # fact | entity | episode | summary
    subject: str = ""           # short label (person / project / topic)
    body: str = ""              # the memory content
    keywords: str = ""          # space-separated keywords for retrieval
    source: str = "chat"        # chat | autofetch | manual | worker
    use_count: int = 0
    created_at: datetime = Field(default_factory=_utcnow)
    last_used: datetime = Field(default_factory=_utcnow)


class Lesson(SQLModel, table=True):
    """A small, reusable thing JARVIS learned — from the user explaining how to get
    unstuck, from Shadow Mode, or entered manually. Retrieved by relevance at the
    start of a task; usage is counted so rarely-used, stale lessons can be pruned."""

    id: str = Field(default_factory=_uid, primary_key=True)
    situation: str                      # when this applies (the trigger / the question)
    fix: str                            # what to do
    tags: str = ""                      # space-separated keywords (apps, topics)
    source: str = "ask_human"          # ask_human | shadow | manual
    skill_id: Optional[str] = None      # optional link to the Workflow it came from
    use_count: int = 0
    created_at: datetime = Field(default_factory=_utcnow)
    last_used: datetime = Field(default_factory=_utcnow)
