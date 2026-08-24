"""
JARVIS — Tool-output compression (TokenJuice-style, with recovery)

Big tool results (long file dumps, JSON, HTML, search output) are expensive to
feed to Claude every turn. This compacts them content-aware BEFORE they hit the
model, but keeps the compaction RECOVERABLE: the full original is cached under a
short hash and a footer marker `⟦tj:<id>⟧` is left behind. If the model needs the
full thing, it calls the `jarvis_retrieve` tool.

Deterministic and cheap — no LLM call. Small results pass through untouched.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import OrderedDict

MIN_COMPRESS = 2000     # don't bother below this many chars
_HEAD = 1400
_TAIL = 700
_CACHE_MAX = 256

_cache: "OrderedDict[str, str]" = OrderedDict()


def _put(text: str) -> str:
    h = hashlib.sha256(text.encode("utf-8", "ignore")).hexdigest()[:12]
    if h in _cache:
        _cache.move_to_end(h)
    else:
        _cache[h] = text
        while len(_cache) > _CACHE_MAX:
            _cache.popitem(last=False)  # FIFO evict
    return h


def get(id_: str) -> str | None:
    return _cache.get(id_)


def classify(tool: str, text: str) -> str:
    t = (tool or "").lower()
    head = text.lstrip()[:1]
    if t in ("web_search",) or "search results" in text[:80].lower():
        return "search"
    if head in ("{", "["):
        return "json"
    if "<html" in text[:200].lower() or "<!doctype" in text[:200].lower():
        return "html"
    if t in ("read_file", "list_directory") or re.search(r"\bdef \w+\(|\bclass \w+|function \w+\(", text[:500]):
        return "code"
    return "text"


def _head_tail(text: str) -> str:
    if len(text) <= _HEAD + _TAIL:
        return text
    return text[:_HEAD] + "\n…[middle omitted]…\n" + text[-_TAIL:]


def _compact(kind: str, text: str) -> str:
    if kind == "json":
        try:
            data = json.loads(text)
            if isinstance(data, list) and len(data) > 8:
                keep = data[:5]
                tail = data[-2:]
                return (json.dumps(keep, default=str)[:_HEAD]
                        + f"\n…[{len(data) - 7} more items omitted]…\n"
                        + json.dumps(tail, default=str)[:_TAIL])
        except Exception:
            pass
        return _head_tail(text)
    if kind == "html":
        stripped = re.sub(r"<[^>]+>", " ", text)
        stripped = re.sub(r"\s+", " ", stripped).strip()
        return _head_tail(stripped)
    # search / code / log / text
    return _head_tail(text)


def compress(tool: str, text: str) -> str:
    """Return a compact, recoverable version of a large tool result (or text as-is)."""
    if not isinstance(text, str) or len(text) < MIN_COMPRESS:
        return text
    kind = classify(tool, text)
    compact = _compact(kind, text)
    if len(compact) >= int(len(text) * 0.9):
        return text  # not worth compacting
    h = _put(text)
    return (compact
            + f"\n\n⟦tj:{h}⟧ (compacted from {len(text)} chars; call "
              f'jarvis_retrieve(id="{h}") for the full original)')


def retrieve(id_: str, start: int | None = None, end: int | None = None) -> str:
    text = get(id_)
    if text is None:
        return f"No cached content for id '{id_}' (it may have expired)."
    if start is not None or end is not None:
        s = start or 0
        e = end if end is not None else len(text)
        return text[s:e]
    return text
