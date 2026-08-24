"""
JARVIS Worker OS — Database engine & sessions

SQLite via SQLModel. The DB path is configurable via JARVIS_DB_PATH (defaults
to ./jarvis.db at the backend root). Use `session_scope()` for a transactional
context manager, or `get_session()` as a FastAPI dependency.
"""

from __future__ import annotations

import logging
import os
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from sqlmodel import Session, SQLModel, create_engine

log = logging.getLogger("jarvis.db")

# Resolve DB path — default to backend/jarvis.db
_default_path = Path(__file__).resolve().parent.parent / "jarvis.db"
DB_PATH = os.getenv("JARVIS_DB_PATH", str(_default_path))

# check_same_thread=False so the async server + scheduler threads can share it.
engine = create_engine(
    f"sqlite:///{DB_PATH}",
    echo=False,
    connect_args={"check_same_thread": False},
)


def init_db() -> None:
    """Create all tables + apply lightweight column migrations. Idempotent."""
    # Importing models registers them on SQLModel.metadata
    from . import models  # noqa: F401

    SQLModel.metadata.create_all(engine)
    _ensure_columns()
    log.info(f"📀 Database ready at {DB_PATH}")


def _ensure_columns() -> None:
    """Add columns introduced after a table was first created (SQLite only)."""
    from . import models
    needed = {
        models.WorkflowRun.__tablename__: [("checkpoint_state", "TEXT DEFAULT '{}'")],
    }
    try:
        with engine.begin() as conn:
            for table, cols in needed.items():
                rows = list(conn.exec_driver_sql(f"PRAGMA table_info({table})"))
                existing = {row[1] for row in rows}
                if not existing:
                    continue  # table not created yet — create_all handles it
                for name, decl in cols:
                    if name not in existing:
                        conn.exec_driver_sql(f"ALTER TABLE {table} ADD COLUMN {name} {decl}")
                        log.info(f"🛠  Added column {table}.{name}")
    except Exception as e:  # pragma: no cover
        log.warning(f"column migration skipped: {e}")


def get_session() -> Iterator[Session]:
    """FastAPI dependency — yields a session and closes it afterwards."""
    with Session(engine) as session:
        yield session


@contextmanager
def session_scope() -> Iterator[Session]:
    """Transactional scope: commits on success, rolls back on error."""
    session = Session(engine)
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
