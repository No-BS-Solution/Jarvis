"""
JARVIS — MCP client

Connects JARVIS to Model Context Protocol servers so it can use the whole MCP
tool ecosystem (filesystem, web fetch, gmail, calendar, …) instead of hand-rolled
Python for every integration. MCP tools are pure API/text — they run on JARVIS's
parallel API lane, so they compose directly with the fan-out orchestrator.

Servers are declared in `backend/mcp_servers.json` (optional). Example:

    {
      "servers": [
        {"name": "filesystem", "command": "npx",
         "args": ["-y", "@modelcontextprotocol/server-filesystem", "C:/Users/Nikola"]},
        {"name": "fetch", "command": "uvx", "args": ["mcp-server-fetch"]}
      ]
    }

Everything degrades gracefully: if the `mcp` package isn't installed, the config
is missing, or a server fails to start, JARVIS runs exactly as before with its
built-in tools — MCP simply adds more.

Tool names are namespaced as ``mcp__<server>__<tool>`` so they never clash with
built-in tools and can be routed back to the right server.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Optional

log = logging.getLogger("jarvis.mcp")

_CONFIG_PATH = Path(__file__).resolve().parent / "mcp_servers.json"
_PREFIX = "mcp__"


# ── Pure helpers (unit-tested) ────────────────────────────────
def prefix_name(server: str, tool: str) -> str:
    return f"{_PREFIX}{server}__{tool}"


def parse_name(prefixed: str) -> Optional[tuple[str, str]]:
    """`mcp__server__tool` -> ('server', 'tool'); None if not an MCP tool name."""
    if not prefixed.startswith(_PREFIX):
        return None
    rest = prefixed[len(_PREFIX):]
    server, sep, tool = rest.partition("__")
    if not sep or not server or not tool:
        return None
    return server, tool


def is_mcp_tool(name: str) -> bool:
    return name.startswith(_PREFIX)


def to_anthropic_tool(server: str, name: str, description: str,
                      input_schema: dict | None) -> dict:
    """Convert an MCP tool into an Anthropic tool definition."""
    schema = input_schema if isinstance(input_schema, dict) else {"type": "object", "properties": {}}
    schema.setdefault("type", "object")
    schema.setdefault("properties", {})
    return {
        "name": prefix_name(server, name),
        "description": f"[{server}] " + (description or name),
        "input_schema": schema,
    }


def load_configs(path: Path | str = _CONFIG_PATH) -> list[dict]:
    """Read + validate server configs. Returns only enabled, well-formed entries."""
    p = Path(path)
    if not p.exists():
        return []
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        log.warning(f"mcp_servers.json is invalid JSON: {e}")
        return []
    servers = data.get("servers", []) if isinstance(data, dict) else []
    out = []
    for s in servers:
        if not isinstance(s, dict):
            continue
        if s.get("enabled") is False:
            continue
        if not s.get("name") or not s.get("command"):
            continue
        out.append({
            "name": str(s["name"]),
            "command": str(s["command"]),
            "args": [str(a) for a in s.get("args", [])],
            "env": {str(k): str(v) for k, v in (s.get("env") or {}).items()},
        })
    return out


# ── Live manager ──────────────────────────────────────────────
class MCPManager:
    """Owns persistent connections to configured MCP servers."""

    def __init__(self, config_path: Path | str = _CONFIG_PATH):
        self.config_path = config_path
        self._tool_defs: list[dict] = []
        self._sessions: dict[str, Any] = {}   # server name -> ClientSession
        self._exit_stack: Any = None
        self.started = False

    def tool_defs(self) -> list[dict]:
        """Anthropic-format tool defs for all connected MCP tools (safe anytime)."""
        return list(self._tool_defs)

    async def startup(self) -> None:
        """Connect to every configured server and discover its tools. Never raises."""
        if self.started:
            return
        self.started = True

        configs = load_configs(self.config_path)
        if not configs:
            log.info("MCP: no servers configured — skipping.")
            return

        try:
            from contextlib import AsyncExitStack
            from mcp import ClientSession, StdioServerParameters
            from mcp.client.stdio import stdio_client
        except Exception:
            log.warning("MCP: `mcp` package not installed — run `pip install mcp` to enable. "
                        "Continuing with built-in tools only.")
            return

        self._exit_stack = AsyncExitStack()
        for cfg_ in configs:
            try:
                params = StdioServerParameters(
                    command=cfg_["command"], args=cfg_["args"], env=cfg_["env"] or None,
                )
                read, write = await self._exit_stack.enter_async_context(stdio_client(params))
                session = await self._exit_stack.enter_async_context(ClientSession(read, write))
                await session.initialize()
                listed = await session.list_tools()
                self._sessions[cfg_["name"]] = session
                for t in listed.tools:
                    schema = getattr(t, "inputSchema", None) or getattr(t, "input_schema", None)
                    self._tool_defs.append(
                        to_anthropic_tool(cfg_["name"], t.name, t.description or "", schema)
                    )
                log.info(f"MCP: '{cfg_['name']}' connected — {len(listed.tools)} tool(s).")
            except Exception as e:
                log.warning(f"MCP: server '{cfg_['name']}' failed to start: {e}")

    async def call(self, prefixed_name: str, arguments: dict) -> str:
        """Invoke an MCP tool by its prefixed name. Returns text; never raises."""
        parsed = parse_name(prefixed_name)
        if not parsed:
            return f"Not an MCP tool: {prefixed_name}"
        server, tool = parsed
        session = self._sessions.get(server)
        if not session:
            return f"MCP server '{server}' is not connected."
        try:
            result = await session.call_tool(tool, arguments or {})
            parts = []
            for item in getattr(result, "content", []) or []:
                text = getattr(item, "text", None)
                if text:
                    parts.append(text)
                elif isinstance(item, dict) and item.get("text"):
                    parts.append(item["text"])
            return "\n".join(parts) if parts else "(no textual result)"
        except Exception as e:
            return f"MCP tool '{tool}' error: {e}"

    async def shutdown(self) -> None:
        if self._exit_stack is not None:
            try:
                await self._exit_stack.aclose()
            except Exception:
                pass
        self._exit_stack = None
        self._sessions.clear()
        self._tool_defs.clear()
        self.started = False


# Module-level singleton.
mcp_manager = MCPManager()
