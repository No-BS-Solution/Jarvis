"""
Tiny mock JARVIS backend for demoing/validating the live scenario runner WITHOUT
a real API key. Speaks the same WebSocket protocol with canned answers.

    python scripts/mock_backend.py            # serves ws://localhost:8123/ws
    # then, in another shell:
    set JARVIS_WS_URL=ws://localhost:8123/ws && python scripts/live_scenarios.py
"""

import asyncio
import json
import os

import websockets

PORT = int(os.getenv("MOCK_PORT", "8123"))


async def handler(ws, *args):
    await ws.send(json.dumps({"type": "status", "data": {"message": "mock online"}}))
    async for raw in ws:
        msg = json.loads(raw)
        if msg.get("type") != "text_input":
            continue
        text = (msg.get("data", {}).get("text") or "").lower()
        await ws.send(json.dumps({"type": "thinking", "data": {}}))

        tools = []
        if "weather" in text:
            tools.append(("get_weather", {"location": "Ljubljana"}, "22°C, sunny"))
        if any(w in text for w in ("search", "find", "research", "buy", "headphone")):
            tools.append(("web_search", {"query": text[:40]}, "top 5 results"))
        if "email" in text or "inbox" in text:
            tools.append(("read_webmail", {"provider": "gmail"}, "2 unread"))
        for name, inp, summ in tools:
            await ws.send(json.dumps({"type": "tool_call", "data": {"tool": name, "input": inp}}))
            await asyncio.sleep(0.05)
            await ws.send(json.dumps({"type": "tool_result", "data": {"tool": name, "summary": summ}}))

        if "weather" in text:
            answer = "In Ljubljana it's 22°C and sunny with light wind."
        elif "tcp" in text or "udp" in text:
            answer = "TCP is reliable and connection-oriented; UDP is connectionless and faster."
        elif "editor" in text and "favourite" in text:
            answer = "Your favourite code editor is Neovim."
        elif "remember" in text:
            answer = "Got it — I'll remember that."
        elif "email" in text or "inbox" in text:
            answer = "Across your inboxes: 2 unread; 1 from your manager needs a reply today."
        else:
            answer = "Here are some options in Ljubljana with links: http://example.com/shop"
        await ws.send(json.dumps({"type": "response_text", "data": {"chunk": answer}}))
        await ws.send(json.dumps({"type": "response_done", "data": {"text": answer}}))


async def main():
    async with websockets.serve(handler, "localhost", PORT):
        print(f"Mock JARVIS backend on ws://localhost:{PORT}/ws")
        await asyncio.Future()


if __name__ == "__main__":
    asyncio.run(main())
