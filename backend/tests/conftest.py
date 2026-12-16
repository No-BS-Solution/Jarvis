"""
Shared test setup.

Point the DB at a throwaway temp file BEFORE anything imports db.database, so
tests never touch the real jarvis.db, then create the schema once per session.
"""

import os
import tempfile

# Must run before db.database is imported anywhere.
_TMP_DB = os.path.join(tempfile.gettempdir(), "jarvis_test.db")
os.environ["JARVIS_DB_PATH"] = _TMP_DB

import pytest


@pytest.fixture(scope="session", autouse=True)
def _init_test_db():
    # Fresh DB each session.
    try:
        if os.path.exists(_TMP_DB):
            os.remove(_TMP_DB)
    except OSError:
        pass
    from db.database import init_db
    init_db()
    yield
    try:
        if os.path.exists(_TMP_DB):
            os.remove(_TMP_DB)
    except OSError:
        pass


@pytest.fixture(autouse=True)
def _clean_memory():
    """Isolate tests: wipe the memory tree before each so recall isn't polluted
    by rows another test wrote (e.g. compression summaries)."""
    from sqlmodel import delete
    from db.database import session_scope
    from db.models import Memory
    with session_scope() as s:
        s.exec(delete(Memory))
    yield



@pytest.fixture(autouse=True)
def _isolated_routines(tmp_path, monkeypatch):
    """Chat-loop tests must never write the user's real routines.json."""
    import routines
    monkeypatch.setattr(routines, "_FILE", tmp_path / "routines.json")
