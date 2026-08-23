"""
JARVIS — Live scenario runner (real end-to-end tests)

Unlike the pytest suite (which mocks the model/tools), this drives the REAL,
running JARVIS over its WebSocket: it sends real task prompts, streams what
JARVIS actually does (tool calls, results, final answer), and scores each
scenario against simple expectations.

PREREQUISITE: the backend must be running →  python main.py   (or START-JARVIS.bat)

USAGE (from the backend/ folder):
    python scripts/live_scenarios.py                 # safe subset (no login needed)
    python scripts/live_scenarios.py --all           # everything (email/meetings too)
    python scripts/live_scenarios.py --only weather,research
    python scripts/live_scenarios.py --list          # list scenario names
    python scripts/live_scenarios.py "your own prompt here"   # ad-hoc one-off

Notes:
  • Scenarios run on ONE connection in order, sharing JARVIS's session memory
    (so the "memory" scenario can teach a fact then ask for it).
  • Email/meeting scenarios need you logged into webmail in the JARVIS browser
    profile (they may pop a browser on first run) and are only included with --all.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time

try:
    import websockets
except Exception:
    print("This runner needs the `websockets` package (it's already a JARVIS dependency).")
    sys.exit(1)

# Windows consoles default to cp1252 and choke on °, arrows, etc. Force UTF-8.
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

WS_URL = os.getenv("JARVIS_WS_URL", "ws://localhost:8000/ws")
PER_STEP_TIMEOUT = 240  # seconds — browser/GUI tasks can be slow


# ── Scenario catalogue ────────────────────────────────────────
# steps: one or more prompts sent in order (last one is scored).
# expect_tools: PASS if ANY of these tools were used (empty = don't care).
# expect_keywords: PASS if ANY keyword appears in the final answer (case-insensitive).
# needs_login: only run under --all (depends on you being signed in).
SCENARIOS = [
    {
        "name": "knowledge",
        "steps": ["In two sentences, explain the difference between TCP and UDP."],
        "expect_tools": [],                      # should answer from its own knowledge
        "expect_keywords": ["tcp", "udp"],
    },
    {
        "name": "weather",
        "steps": ["What's the weather in Ljubljana right now?"],
        "expect_tools": ["get_weather"],
        "expect_keywords": ["ljubljana", "°", "temp", "degree", "wind", "cloud", "rain", "sun"],
    },
    {
        "name": "research",
        "steps": ["Find where I can buy a Logitech MX Master 3S in Ljubljana. Give me shops with links."],
        "expect_tools": ["web_search", "browser_agent", "smart_browser_execute"],
        "expect_keywords": ["ljubljana", "http", "shop", "store", "price", "€", "eur", "bang"],
    },
    {
        "name": "memory",
        "steps": [
            "Remember that my favourite code editor is Neovim.",
            "What is my favourite code editor?",
        ],
        "expect_tools": [],                      # learn_user_fact optional; recall is what matters
        "expect_keywords": ["neovim"],
    },
    {
        "name": "compound_parallel",
        "steps": ["Two things at once: tell me the weather in Ljubljana AND search for the best noise-cancelling headphones 2026."],
        "expect_tools": ["get_weather", "web_search"],
        "expect_keywords": ["ljubljana", "headphone"],
    },
    {
        "name": "email_all",
        "steps": ["Check my email and summarise what's new and what needs a reply."],
        "expect_tools": ["read_webmail", "open_email", "read_emails", "browser_agent"],
        "expect_keywords": ["email", "inbox", "unread", "reply", "message", "nothing"],
        "needs_login": True,
    },
    {
        "name": "meetings",
        "steps": ["Summarise my most recent meeting and list the action items."],
        "expect_tools": ["read_meetings"],
        "expect_keywords": ["meeting", "action", "summary", "no meetings"],
        "needs_login": True,
    },
]


class Colors:
    OK = "\033[92m"; WARN = "\033[93m"; ERR = "\033[91m"; DIM = "\033[90m"; BOLD = "\033[1m"; END = "\033[0m"


def c(txt, col):
    return f"{col}{txt}{Colors.END}"


async def _run_prompt(ws, prompt: str) -> dict:
    """Send one prompt; stream events until response_done. Returns a result dict."""
    await ws.send(json.dumps({"type": "text_input", "data": {"text": prompt}}))

    tools_called: list[str] = []
    answer_parts: list[str] = []
    final_text = ""
    error = None
    t0 = time.perf_counter()

    while True:
        try:
            raw = await asyncio.wait_for(ws.recv(), timeout=PER_STEP_TIMEOUT)
        except asyncio.TimeoutError:
            error = f"timed out after {PER_STEP_TIMEOUT}s"
            break

        msg = json.loads(raw)
        mtype = msg.get("type", "")
        data = msg.get("data", {}) or {}

        if mtype == "status":
            continue  # initial status / heartbeat ping
        if mtype == "thinking":
            print(c("   … thinking", Colors.DIM))
        elif mtype == "tool_call":
            tool = data.get("tool", "?")
            tools_called.append(tool)
            inp = json.dumps(data.get("input", {}), default=str)
            if len(inp) > 90:
                inp = inp[:89] + "…"
            print(c(f"   → {tool} {inp}", Colors.DIM))
        elif mtype == "tool_result":
            summ = (data.get("summary") or "").replace("\n", " ")
            if len(summ) > 90:
                summ = summ[:89] + "…"
            print(c(f"   ✓ {data.get('tool','?')}: {summ}", Colors.DIM))
        elif mtype == "response_text":
            answer_parts.append(data.get("chunk", ""))
        elif mtype == "response_done":
            final_text = data.get("text") or "".join(answer_parts)
            if data.get("error"):
                error = "backend error"
            if data.get("cancelled"):
                error = "cancelled"
            break
        elif mtype == "error":
            error = data.get("message", "error")
            # an error is usually followed by response_done; keep reading briefly
        # ignore tts_audio / speaking / listening etc.

    return {
        "tools": tools_called,
        "answer": final_text.strip(),
        "error": error,
        "seconds": round(time.perf_counter() - t0, 1),
    }


def _score(sc: dict, res: dict) -> tuple[bool, list[str]]:
    notes = []
    ok = True
    if res["error"]:
        return False, [f"error: {res['error']}"]
    if not res["answer"]:
        return False, ["empty answer"]

    exp_tools = sc.get("expect_tools") or []
    if exp_tools:
        if any(t in res["tools"] for t in exp_tools):
            notes.append(f"used {[t for t in res['tools'] if t in exp_tools]}")
        else:
            ok = False
            notes.append(f"expected one of {exp_tools}, used {res['tools'] or 'none'}")

    exp_kw = sc.get("expect_keywords") or []
    if exp_kw:
        low = res["answer"].lower()
        hit = [k for k in exp_kw if k.lower() in low]
        if hit:
            notes.append(f"matched {hit}")
        else:
            ok = False
            notes.append(f"no expected keyword {exp_kw}")
    return ok, notes


async def run(scenarios: list[dict]) -> int:
    print(c(f"\nConnecting to {WS_URL} …", Colors.BOLD))
    try:
        ws = await websockets.connect(WS_URL, max_size=None, open_timeout=10)
    except Exception as e:
        print(c(f"Could not connect — is the backend running? ({e})", Colors.ERR))
        print("Start it with:  python main.py")
        return 2

    results = []
    async with ws:
        for sc in scenarios:
            print(c(f"\n━━ {sc['name']} ━━", Colors.BOLD))
            res = None
            for i, prompt in enumerate(sc["steps"]):
                tag = f"[{i+1}/{len(sc['steps'])}] " if len(sc["steps"]) > 1 else ""
                print(c(f"  {tag}you: {prompt}", Colors.END))
                res = await _run_prompt(ws, prompt)
            ok, notes = _score(sc, res)
            ans = res["answer"].replace("\n", " ")
            if len(ans) > 220:
                ans = ans[:219] + "…"
            print(c(f"  jarvis: {ans}", Colors.END))
            verdict = c("PASS", Colors.OK) if ok else c("CHECK", Colors.WARN)
            print(f"  {verdict}  ({res['seconds']}s)  " + c("· ".join(notes), Colors.DIM))
            results.append((sc["name"], ok, res["seconds"]))

    # Scorecard
    passed = sum(1 for _, ok, _ in results if ok)
    print(c(f"\n════ {passed}/{len(results)} passed ════", Colors.BOLD))
    for name, ok, secs in results:
        mark = c("✓", Colors.OK) if ok else c("‽", Colors.WARN)
        print(f"  {mark} {name:<18} {secs}s")
    print(c("\n('CHECK' = ran fine but didn't match the heuristic — read the answer and judge.)\n", Colors.DIM))
    return 0 if passed == len(results) else 1


def main():
    ap = argparse.ArgumentParser(description="Run real end-to-end JARVIS scenarios.")
    ap.add_argument("prompt", nargs="*", help="Ad-hoc prompt to run instead of the catalogue.")
    ap.add_argument("--all", action="store_true", help="Include login-dependent scenarios (email/meetings).")
    ap.add_argument("--only", default="", help="Comma-separated scenario names to run.")
    ap.add_argument("--list", action="store_true", help="List scenario names and exit.")
    args = ap.parse_args()

    if args.list:
        for s in SCENARIOS:
            flag = " (needs login)" if s.get("needs_login") else ""
            print(f"  {s['name']}{flag}")
        return

    if args.prompt:
        text = " ".join(args.prompt)
        scenarios = [{"name": "adhoc", "steps": [text], "expect_tools": [], "expect_keywords": []}]
    elif args.only:
        want = {n.strip() for n in args.only.split(",") if n.strip()}
        scenarios = [s for s in SCENARIOS if s["name"] in want]
        if not scenarios:
            print(f"No scenarios matched {want}. Use --list to see names.")
            return
    else:
        scenarios = [s for s in SCENARIOS if args.all or not s.get("needs_login")]

    rc = asyncio.run(run(scenarios))
    sys.exit(rc)


if __name__ == "__main__":
    main()
