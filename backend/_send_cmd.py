"""One-shot client: send a text command to Jarvis over the WS and print its reply."""
import asyncio, json, sys
import websockets

CMD = "Check my Gmail inbox and create a concise summary of my recent unread emails."

async def main():
    uri = "ws://localhost:8000/ws"
    async with websockets.connect(uri, max_size=None) as ws:
        await ws.send(json.dumps({"type": "text_input", "data": {"text": CMD}}))
        while True:
            try:
                raw = await asyncio.wait_for(ws.recv(), timeout=180)
            except asyncio.TimeoutError:
                print("\n[timeout waiting for response]")
                break
            msg = json.loads(raw)
            t = msg.get("type")
            d = msg.get("data", {})
            if t == "tool_call":
                print(f"[tool_call] {d.get('tool')} {json.dumps(d.get('input',{}))[:200]}")
            elif t == "tool_result":
                print(f"[tool_result] {d.get('tool')}: {str(d.get('summary',''))[:300]}")
            elif t == "response_done":
                print("\n=== JARVIS RESPONSE ===")
                print(d.get("text", ""))
                if d.get("error"):
                    print("[error flag set]")
                break
            elif t == "error":
                print(f"[error] {d.get('message')}")

asyncio.run(main())
