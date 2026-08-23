"""
Proves the live scenario runner (scripts/live_scenarios.py) actually works: we
stand up a mock backend that speaks JARVIS's WebSocket protocol, point the runner
at it, and assert it drives prompts, captures tool calls, and scores correctly.
"""

import asyncio
import importlib.util
import json
import os
import sys

import pytest

try:
    import websockets
except Exception:  # pragma: no cover
    websockets = None

_SCRIPTS = os.path.join(os.path.dirname(os.path.dirname(__file__)), "scripts")


def _load_runner():
    spec = importlib.util.spec_from_file_location(
        "live_scenarios", os.path.join(_SCRIPTS, "live_scenarios.py")
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


async def _mock_backend(ws, *args):
    """Speak just enough of the JARVIS protocol to answer a couple of prompts."""
    await ws.send(json.dumps({"type": "status", "data": {"message": "online"}}))
    async for raw in ws:
        msg = json.loads(raw)
        if msg.get("type") != "text_input":
            continue
        text = (msg.get("data", {}).get("text") or "").lower()
        await ws.send(json.dumps({"type": "thinking", "data": {}}))

        tools = []
        if "weather" in text:
            tools.append(("get_weather", {"location": "Ljubljana"}, "22C, sunny"))
        if "search" in text or "find" in text or "research" in text:
            tools.append(("web_search", {"query": "headphones"}, "5 results"))
        for name, inp, summ in tools:
            await ws.send(json.dumps({"type": "tool_call", "data": {"tool": name, "input": inp}}))
            await ws.send(json.dumps({"type": "tool_result", "data": {"tool": name, "summary": summ}}))

        if "weather" in text:
            answer = "In Ljubljana it's 22°C and sunny."
        elif "tcp" in text or "udp" in text:
            answer = "TCP is reliable/connection-oriented; UDP is connectionless and faster."
        else:
            answer = "Here are some options with links: http://example.com"
        await ws.send(json.dumps({"type": "response_text", "data": {"chunk": answer}}))
        await ws.send(json.dumps({"type": "response_done", "data": {"text": answer}}))


@pytest.mark.skipif(websockets is None, reason="websockets not installed")
async def test_runner_drives_mock_backend_and_scores():
    runner = _load_runner()

    server = await websockets.serve(_mock_backend, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    runner.WS_URL = f"ws://127.0.0.1:{port}/ws"
    runner.PER_STEP_TIMEOUT = 10

    scenarios = [
        {"name": "knowledge", "steps": ["explain tcp and udp"],
         "expect_tools": [], "expect_keywords": ["tcp", "udp"]},
        {"name": "weather", "steps": ["what's the weather in Ljubljana"],
         "expect_tools": ["get_weather"], "expect_keywords": ["ljubljana"]},
    ]
    try:
        rc = await runner.run(scenarios)
    finally:
        server.close()
        await server.wait_closed()

    assert rc == 0  # both scenarios passed against the mock


@pytest.mark.skipif(websockets is None, reason="websockets not installed")
async def test_runner_flags_missing_tool():
    """A scenario expecting a tool the backend never calls should be flagged (rc=1)."""
    runner = _load_runner()

    server = await websockets.serve(_mock_backend, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    runner.WS_URL = f"ws://127.0.0.1:{port}/ws"
    runner.PER_STEP_TIMEOUT = 10

    scenarios = [
        {"name": "expects_browser", "steps": ["explain tcp and udp"],
         "expect_tools": ["browser_agent"], "expect_keywords": []},  # mock won't call it
    ]
    try:
        rc = await runner.run(scenarios)
    finally:
        server.close()
        await server.wait_closed()

    assert rc == 1
