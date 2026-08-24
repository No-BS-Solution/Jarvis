"""Model router: tier mapping, env overrides, fallback chain."""

import brain.router as router
from config import cfg


def test_pick_tiers():
    assert router.pick("fast") == router.HAIKU
    assert router.pick("summarize") == router.HAIKU
    assert router.pick("reasoning") == router.OPUS
    assert router.pick("agentic") == cfg.CLAUDE_MODEL      # honours configured default
    assert router.pick("unknown-hint") == cfg.CLAUDE_MODEL  # falls back to default


def test_env_override(monkeypatch):
    monkeypatch.setenv("CLAUDE_MODEL_FAST", "claude-test-fast")
    assert router.pick("fast") == "claude-test-fast"


def test_fallback_chain_dedups_and_orders():
    chain = router.fallback_chain("fast")
    assert chain[0] == router.pick("fast")
    assert len(chain) == len(set(chain))  # no duplicates
    assert router.SONNET in chain or cfg.CLAUDE_MODEL in chain
