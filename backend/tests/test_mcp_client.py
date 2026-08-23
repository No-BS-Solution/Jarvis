"""MCP client: name mapping, config parsing, tool conversion, graceful no-op."""

import json

import pytest

import mcp_client as mc


def test_name_prefix_and_parse_roundtrip():
    name = mc.prefix_name("filesystem", "read_file")
    assert name == "mcp__filesystem__read_file"
    assert mc.parse_name(name) == ("filesystem", "read_file")
    assert mc.is_mcp_tool(name)
    assert not mc.is_mcp_tool("web_search")
    assert mc.parse_name("web_search") is None
    assert mc.parse_name("mcp__broken") is None


def test_to_anthropic_tool_shape():
    t = mc.to_anthropic_tool("fs", "read", "Read a file", {"type": "object", "properties": {"p": {}}})
    assert t["name"] == "mcp__fs__read"
    assert t["description"].startswith("[fs]")
    assert t["input_schema"]["type"] == "object"

    # Missing schema is defaulted, not crashed.
    t2 = mc.to_anthropic_tool("fs", "noop", "", None)
    assert t2["input_schema"] == {"type": "object", "properties": {}}


def test_load_configs_filters_disabled_and_malformed(tmp_path):
    cfg = {
        "servers": [
            {"name": "a", "command": "npx", "args": ["x"]},
            {"name": "b", "command": "uvx", "enabled": False},   # disabled → dropped
            {"name": "c"},                                        # no command → dropped
            {"command": "nope"},                                  # no name → dropped
            "garbage",                                             # not a dict → dropped
        ]
    }
    p = tmp_path / "mcp_servers.json"
    p.write_text(json.dumps(cfg), encoding="utf-8")
    out = mc.load_configs(p)
    assert [s["name"] for s in out] == ["a"]
    assert out[0]["args"] == ["x"]


def test_load_configs_missing_file_returns_empty(tmp_path):
    assert mc.load_configs(tmp_path / "does_not_exist.json") == []


async def test_startup_is_noop_without_config(tmp_path):
    mgr = mc.MCPManager(config_path=tmp_path / "none.json")
    await mgr.startup()
    assert mgr.tool_defs() == []
    # Calling an MCP tool with no server connected fails gracefully (no raise).
    msg = await mgr.call("mcp__x__y", {})
    assert "not connected" in msg
    await mgr.shutdown()
