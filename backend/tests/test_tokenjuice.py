"""TokenJuice-style compression: compact large tool output, recover via retrieve."""

import json

import compression as tj


def test_small_output_passthrough():
    assert tj.compress("read_file", "short text") == "short text"


def test_large_output_is_compacted_and_recoverable():
    original = "LINE\n" * 2000  # ~10k chars
    out = tj.compress("read_file", original)
    assert len(out) < len(original)
    assert "⟦tj:" in out                       # recovery marker present
    # Extract the id and retrieve the full original.
    marker = out.split("⟦tj:")[1].split("⟧")[0]
    assert tj.retrieve(marker) == original


def test_retrieve_range():
    original = "abcdefghij" * 300
    out = tj.compress("read_file", original)
    marker = out.split("⟦tj:")[1].split("⟧")[0]
    assert tj.retrieve(marker, 0, 5) == original[0:5]


def test_retrieve_unknown_id():
    assert "No cached content" in tj.retrieve("deadbeef")


def test_classify():
    assert tj.classify("web_search", "🔍 Search results for X") == "search"
    assert tj.classify("x", '{"a": 1}') == "json"
    assert tj.classify("x", "<html><body>hi</body></html>") == "html"
    assert tj.classify("read_file", "def foo():\n    pass\n" * 50) == "code"


def test_json_array_compaction_keeps_head_and_tail():
    data = [{"i": i, "v": "x" * 20} for i in range(100)]
    out = tj.compress("some_tool", json.dumps(data))
    assert "more items omitted" in out
    marker = out.split("⟦tj:")[1].split("⟧")[0]
    assert tj.retrieve(marker) == json.dumps(data)
