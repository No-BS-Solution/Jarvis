"""
The desktop is a single resource; API/text work is not. These tests prove the
two-lane model: desktop-control tools serialize (one at a time), API tools run
in parallel.
"""

import asyncio
import time

import pytest

import concurrency
from concurrency import run_tool, is_exclusive


def test_exclusive_classification():
    # Desktop / GUI control → exclusive lane.
    assert is_exclusive("click")
    assert is_exclusive("ui_click")
    assert is_exclusive("open_application")
    assert is_exclusive("browser_agent")
    assert is_exclusive("request_approval")  # blocking prompt — serialized
    # Pure API / text → parallel lane.
    assert not is_exclusive("web_search")
    assert not is_exclusive("read_meetings")
    assert not is_exclusive("get_weather")


async def _timed(name, timeline, sleep=0.15):
    timeline.append(("start", name, time.perf_counter()))
    await asyncio.sleep(sleep)
    timeline.append(("end", name, time.perf_counter()))
    return name


async def test_api_tools_run_in_parallel():
    timeline = []
    t0 = time.perf_counter()
    await asyncio.gather(
        run_tool("web_search", lambda: _timed("web_search", timeline)),
        run_tool("read_meetings", lambda: _timed("read_meetings", timeline)),
        run_tool("get_weather", lambda: _timed("get_weather", timeline)),
    )
    wall = time.perf_counter() - t0
    # Three 0.15s tasks in parallel finish well under the 0.45s serial time.
    assert wall < 0.35, f"expected parallel, took {wall:.3f}s"
    # Overlap: every task started before any task ended.
    starts = [t for k, _, t in timeline if k == "start"]
    ends = [t for k, _, t in timeline if k == "end"]
    assert max(starts) < min(ends)


async def test_desktop_tools_serialize():
    timeline = []
    t0 = time.perf_counter()
    await asyncio.gather(
        run_tool("click", lambda: _timed("click", timeline)),
        run_tool("ui_click", lambda: _timed("ui_click", timeline)),
        run_tool("type_text", lambda: _timed("type_text", timeline)),
    )
    wall = time.perf_counter() - t0
    # Serialized behind the desktop lock → roughly the sum of the three sleeps.
    assert wall >= 0.40, f"expected serialized, took {wall:.3f}s"
    # No overlap: each task ends before the next starts.
    events = sorted(timeline, key=lambda e: e[2])
    depth = 0
    for kind, _, _ in events:
        depth += 1 if kind == "start" else -1
        assert depth <= 1, "two desktop tools ran concurrently"


async def test_mixed_lanes_overlap():
    """A desktop tool and an API tool use different primitives → they overlap."""
    timeline = []
    t0 = time.perf_counter()
    await asyncio.gather(
        run_tool("open_application", lambda: _timed("open_application", timeline)),
        run_tool("web_search", lambda: _timed("web_search", timeline)),
    )
    wall = time.perf_counter() - t0
    assert wall < 0.28, f"expected overlap across lanes, took {wall:.3f}s"


async def test_same_target_serializes():
    """Two desktop tools on the SAME target share one lock → serialize."""
    timeline = []
    t0 = time.perf_counter()
    await asyncio.gather(
        run_tool("click", lambda: _timed("a", timeline), target="main"),
        run_tool("ui_click", lambda: _timed("b", timeline), target="main"),
    )
    wall = time.perf_counter() - t0
    assert wall >= 0.28, f"expected serialized on one target, took {wall:.3f}s"


async def test_different_targets_run_in_parallel():
    """Desktop tools on DIFFERENT targets (e.g. main screen vs a sandbox) hold
    separate locks → their GUI actions overlap. This is the fleet foundation."""
    timeline = []
    t0 = time.perf_counter()
    await asyncio.gather(
        run_tool("click", lambda: _timed("main", timeline), target="main"),
        run_tool("click", lambda: _timed("sandbox", timeline), target="sandbox-1"),
    )
    wall = time.perf_counter() - t0
    assert wall < 0.28, f"expected parallel across targets, took {wall:.3f}s"
    # Overlap: both started before either ended.
    starts = [t for k, _, t in timeline if k == "start"]
    ends = [t for k, _, t in timeline if k == "end"]
    assert max(starts) < min(ends)
