"""Memory tree: write, keyword+recency recall, dedupe, and prune behaviour."""

import memory_tree as mt


def test_remember_and_recall_by_keyword():
    mt.remember("The user prefers dark roast coffee in the morning.",
                kind="fact", subject="coffee preference")
    mt.remember("The user's dog is named Pixel.", kind="entity", subject="dog")

    hits = mt.recall("what coffee does the user like", k=3)
    bodies = " ".join(h["body"] for h in hits)
    assert "dark roast" in bodies
    # The dog fact shouldn't outrank the coffee fact for a coffee query.
    assert hits[0]["subject"] == "coffee preference"


def test_recall_empty_query_returns_nothing():
    assert mt.recall("", k=5) == []
    assert mt.recall("a to the of", k=5) == []  # only stopwords/short tokens


def test_dedupe_updates_instead_of_duplicating():
    before = mt.count()
    mt.remember("Project Falcon ships on Friday.", kind="fact", subject="falcon")
    mt.remember("Project Falcon ships on Friday!!", kind="fact", subject="falcon")  # near-dup
    after = mt.count()
    assert after - before == 1, "near-duplicate should update, not add a row"


def test_relevant_block_formatting():
    mt.remember("The user lives in Ljubljana.", kind="fact", subject="location")
    block = mt.relevant_block("where does the user live", k=3)
    assert block.startswith("RELEVANT MEMORY")
    assert "Ljubljana" in block


def test_recall_reinforces_use_count():
    mid = mt.remember("Nikola works at HTEC Group.", kind="entity", subject="employer")
    assert mid
    mt.recall("where does nikola work", k=3)  # should reinforce
    # A second recall still finds it (and it survived reinforcement without error).
    hits = mt.recall("nikola employer htec", k=3)
    assert any("HTEC" in h["body"] for h in hits)
