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


def test_choose_cheap_by_default_strong_when_agentic(monkeypatch):
    monkeypatch.delenv("JARVIS_FORCE_CHEAP", raising=False)
    # Simple chat → cheap model.
    assert router.choose("how are you today?", "desktop") == router.CHEAP
    # Agentic request → the configured strong model.
    assert router.choose("research the best headphones and where to buy them", "desktop") == cfg.CLAUDE_MODEL
    assert router.choose("open figma and add a text layer", "desktop") == cfg.CLAUDE_MODEL


def test_choose_telegram_and_background_stay_cheap():
    assert router.choose("research and open figma", "telegram") == router.CHEAP
    assert router.choose("research and open figma", "worker") == router.CHEAP


def test_force_cheap_env(monkeypatch):
    monkeypatch.setenv("JARVIS_FORCE_CHEAP", "1")
    assert router.choose("research the best headphones", "desktop") == router.CHEAP


def test_estimate_cost():
    # 1M input + 1M output on Haiku = 0.80 + 4.0 = 4.80
    assert router.estimate_cost(router.HAIKU, 1_000_000, 1_000_000) == 4.8
    assert router.estimate_cost(router.SONNET, 0, 0) == 0.0
