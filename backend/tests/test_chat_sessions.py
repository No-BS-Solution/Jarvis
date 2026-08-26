"""
Multi-session chat history: create / append / list / open / delete, auto-titling,
and migration of the old flat chat_history.json into one session.
"""

import json

import pytest

import chat_sessions as cs


@pytest.fixture(autouse=True)
def _isolate(tmp_path, monkeypatch):
    monkeypatch.setattr(cs, "_FILE", str(tmp_path / "chats.json"))
    monkeypatch.setattr(cs, "_OLD_FLAT", str(tmp_path / "chat_history.json"))
    yield


def test_append_creates_active_session_and_autotitles():
    cs.append("user", "How do I set up IMAP for Gmail?")
    cs.append("jarvis", "Use an App Password…")
    sessions = cs.list_sessions()
    assert len(sessions) == 1
    assert sessions[0]["count"] == 2
    # Title comes from the first user message.
    assert sessions[0]["title"].startswith("How do I set up IMAP")
    assert cs.get_active_id() == sessions[0]["id"]


def test_new_session_is_separate_and_active():
    cs.append("user", "first chat")
    first = cs.get_active_id()
    s2 = cs.create_session()
    assert cs.get_active_id() == s2["id"] != first
    cs.append("user", "second chat")
    # Two distinct sessions; new messages went to the second.
    sessions = {s["id"]: s for s in cs.list_sessions()}
    assert len(sessions) == 2
    assert sessions[s2["id"]]["count"] == 1
    assert sessions[first]["count"] == 1


def test_open_switches_active():
    cs.append("user", "chat A")
    a = cs.get_active_id()
    cs.create_session()
    cs.append("user", "chat B")
    assert cs.set_active(a) is True
    assert cs.get_active_id() == a
    assert cs.set_active("nope") is False


def test_get_history_returns_active_only():
    cs.append("user", "A1")
    cs.create_session()
    cs.append("user", "B1")
    cs.append("jarvis", "B2")
    hist = cs.get_history()
    assert [m["text"] for m in hist] == ["B1", "B2"]


def test_delete_active_reassigns_active():
    cs.append("user", "one")
    one = cs.get_active_id()
    cs.create_session()
    cs.append("user", "two")
    two = cs.get_active_id()
    assert cs.delete(two) is True
    # Active falls back to a remaining session, not None.
    assert cs.get_active_id() == one
    assert cs.delete("missing") is False


def test_rename():
    cs.append("user", "hi")
    sid = cs.get_active_id()
    assert cs.rename(sid, "My important chat") is True
    assert cs.get_session(sid)["title"] == "My important chat"


def test_search_across_all_sessions():
    cs.append("user", "Let's plan a trip to Ljubljana in October")
    cs.append("jarvis", "Sure, here are hotels in Ljubljana…")
    cs.create_session()
    cs.append("user", "Unrelated: fix my python bug")
    hits = cs.search("ljubljana")
    assert len(hits) == 1
    assert "Ljubljana" in hits[0]["snippets"][0]
    # No match → empty; blank query → empty.
    assert cs.search("nonexistent-topic") == []
    assert cs.search("") == []


def test_migrates_old_flat_log(tmp_path, monkeypatch):
    # Seed the OLD flat file, then a fresh load should migrate it to one session.
    old = [
        {"role": "user", "text": "old question", "ts": "2026-01-01T10:00:00.000"},
        {"role": "jarvis", "text": "old answer", "ts": "2026-01-01T10:00:05.000"},
    ]
    with open(cs._OLD_FLAT, "w", encoding="utf-8") as f:
        json.dump(old, f)
    sessions = cs.list_sessions()
    assert len(sessions) == 1
    assert sessions[0]["count"] == 2
    assert sessions[0]["title"] == "old question"
    hist = cs.get_history()
    assert [m["text"] for m in hist] == ["old question", "old answer"]
