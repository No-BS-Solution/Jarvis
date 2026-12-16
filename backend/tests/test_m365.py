"""M365 Graph fast path: token refresh, per-account calendar/mail formatting (HTTP mocked)."""

import json

import httpx

from config import cfg
from tools import m365


def _setup(monkeypatch, tmp_path, accounts, handler):
    monkeypatch.setattr(cfg, "GRAPH_CLIENT_ID", "cid")
    monkeypatch.setattr(m365, "_TOKENS", tmp_path / "graph_tokens.json")
    (tmp_path / "graph_tokens.json").write_text(json.dumps(accounts))
    m365._access.clear()
    seen = []
    real = httpx.AsyncClient

    def client(**kw):
        def h(req):
            seen.append(req)
            return handler(req)
        return real(transport=httpx.MockTransport(h), **kw)
    monkeypatch.setattr(m365.httpx, "AsyncClient", client)
    return seen


async def test_calendar_refreshes_token_and_lists_events(monkeypatch, tmp_path):
    def handler(req):
        if req.url.path.endswith("/token"):
            return httpx.Response(200, json={"access_token": "AT", "refresh_token": "RT2", "expires_in": 3600})
        assert req.headers["authorization"] == "Bearer AT"
        return httpx.Response(200, json={"value": [
            {"subject": "Standup", "start": {"dateTime": "2026-12-16T08:00:00.0000000"},
             "end": {"dateTime": "2026-12-16T08:15:00.0000000"}, "location": {"displayName": "Teams"}},
            {"subject": "Cancelled one", "isCancelled": True, "start": {"dateTime": "2026-12-16T09:00:00"},
             "end": {"dateTime": "2026-12-16T10:00:00"}},
        ]})
    seen = _setup(monkeypatch, tmp_path, {"htec": {"refresh_token": "RT"}}, handler)
    out = await m365.read_calendar("2026-12-16")
    assert "── htec ──" in out and "Standup" in out and "Cancelled" not in out
    view = [r for r in seen if "calendarView" in r.url.path][0]
    assert "startDateTime" in str(view.url) and "endDateTime" in str(view.url)
    assert json.loads((tmp_path / "graph_tokens.json").read_text())["htec"]["refresh_token"] == "RT2"  # rotated


async def test_one_account_failing_does_not_hide_the_others(monkeypatch, tmp_path):
    def handler(req):
        if req.url.path.endswith("/token"):
            body = req.content.decode()
            if "RT_BAD" in body:
                return httpx.Response(400, json={"error": "invalid_grant"})
            return httpx.Response(200, json={"access_token": "AT", "expires_in": 3600})
        return httpx.Response(200, json={"value": [{"from": {"emailAddress": {"name": "Ana"}},
                                                    "subject": "Report", "bodyPreview": "see attached",
                                                    "receivedDateTime": "2026-12-16T07:30:00Z"}]})
    _setup(monkeypatch, tmp_path, {"a": {"refresh_token": "RT_OK"}, "b": {"refresh_token": "RT_BAD"}}, handler)
    out = await m365.read_mail()
    assert "Ana: Report" in out and "── b ── error" in out and "reconnect" in out


async def test_not_connected(monkeypatch, tmp_path):
    _setup(monkeypatch, tmp_path, {}, lambda r: httpx.Response(500))
    assert (await m365.read_calendar()).count("M365_NOT_CONNECTED") == 1
