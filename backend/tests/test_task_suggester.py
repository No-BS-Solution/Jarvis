"""Task suggester — the pure parse/dedupe helpers (the model call isn't unit-tested)."""

from task_suggester import _parse_suggestions, _dedupe, _norm


def test_parse_fenced_json_and_plain_strings():
    out = _parse_suggestions('```json\n[{"text":"Reply to Dusan","source":"email"},"Send invoice"]\n```')
    assert out[0] == {"text": "Reply to Dusan", "source": "email"}
    assert out[1] == {"text": "Send invoice", "source": ""}


def test_parse_bad_input_returns_empty():
    assert _parse_suggestions("") == []
    assert _parse_suggestions("no json here") == []
    assert _parse_suggestions("[not valid json") == []


def test_dedupe_drops_exact_and_contained():
    sugs = [
        {"text": "Send the invoice", "source": ""},     # exact dup of an open task
        {"text": "Call the bank about the loan", "source": ""},  # contains an open task
        {"text": "Book flights to Berlin", "source": "email"},   # new → kept
    ]
    open_texts = ["send the invoice", "call the bank"]
    out = _dedupe(sugs, open_texts, 6)
    assert [s["text"] for s in out] == ["Book flights to Berlin"]


def test_dedupe_drops_internal_duplicates_and_respects_limit():
    sugs = [{"text": "Task A"}, {"text": "task a"}, {"text": "Task B"}, {"text": "Task C"}]
    out = _dedupe(sugs, [], 2)
    assert [s["text"] for s in out] == ["Task A", "Task B"]


def test_norm():
    assert _norm("  Hello   World ") == "hello world"
