"""
JARVIS — Memory Tree

A durable, structured memory for JARVIS: facts about the user, entities
(people / projects / apps), episodes (what happened during runs) and auto-fetched
summaries (recent email / meetings). It's the spine everything else reads and
writes: the chat brain injects a compact relevant block into the prompt,
auto-fetch writes summaries here, and workers can record episodes.

Retrieval is keyword + recency (cheap, no embeddings, works offline). The schema
carries `keywords` and timestamps so a semantic (vector) index can be bolted on
later as a second ranker without changing callers.

Everything here is best-effort and never raises into the caller — memory must
never break a task.
"""

from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta, timezone

from sqlmodel import select

from db.database import session_scope
from db.models import Memory

log = logging.getLogger("jarvis.memory_tree")

_STOP = {
    "the", "a", "an", "and", "or", "to", "of", "in", "on", "for", "with", "is",
    "it", "this", "that", "your", "you", "i", "me", "my", "we", "do", "does",
    "then", "into", "from", "at", "by", "as", "be", "are", "was", "will", "can",
    "have", "has", "had", "about", "what", "when", "where", "who", "how", "if",
}

_MAX_MEMORIES = 2000  # hard cap; least-used + oldest evicted beyond this
_VALID_KINDS = {"fact", "entity", "episode", "summary"}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime | None) -> datetime:
    if dt is None:
        return _now()
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _tokens(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", (text or "").lower())
    return {w for w in words if len(w) >= 3 and w not in _STOP}


def _recency_boost(dt: datetime | None) -> float:
    """Small positive nudge for recent memories (0..1.5)."""
    age_days = (_now() - _aware(dt)).total_seconds() / 86400.0
    if age_days <= 1:
        return 1.5
    if age_days <= 7:
        return 1.0
    if age_days <= 30:
        return 0.5
    return 0.0


# ── Write ─────────────────────────────────────────────────────
def remember(body: str, *, kind: str = "fact", subject: str = "",
             keywords: str = "", source: str = "chat", dedupe: bool = True) -> str | None:
    """Store a memory. If a near-duplicate exists, refresh it instead. Returns id."""
    body = (body or "").strip()
    if not body:
        return None
    if kind not in _VALID_KINDS:
        kind = "fact"
    if not keywords:
        keywords = " ".join(sorted(_tokens(subject + " " + body)))

    try:
        body_tokens = _tokens(body)
        with session_scope() as s:
            if dedupe:
                best, best_overlap = None, 0.0
                for row in s.exec(select(Memory).where(Memory.kind == kind)).all():
                    other = _tokens(row.body)
                    if not other:
                        continue
                    overlap = len(body_tokens & other) / max(1, len(body_tokens | other))
                    if overlap > best_overlap:
                        best, best_overlap = row, overlap
                if best is not None and best_overlap >= 0.7:
                    best.body = body
                    best.subject = subject or best.subject
                    best.keywords = keywords or best.keywords
                    best.last_used = _now()
                    s.add(best)
                    s.flush()
                    return best.id

            mem = Memory(kind=kind, subject=subject[:120], body=body,
                         keywords=keywords, source=source)
            s.add(mem)
            s.flush()
            mid = mem.id
        log.info(f"🧠 Remembered [{kind}] {subject[:40]}: {body[:60]}")
        return mid
    except Exception as e:  # pragma: no cover
        log.warning(f"remember failed: {e}")
        return None


# ── Read ──────────────────────────────────────────────────────
def recall(query: str, *, k: int = 5, kinds: set[str] | None = None,
           reinforce: bool = True) -> list[dict]:
    """Return up to k memories most relevant to `query` (keyword overlap + recency)."""
    q_tokens = _tokens(query)
    if not q_tokens:
        return []
    try:
        scored: list[tuple[float, object]] = []
        with session_scope() as s:
            stmt = select(Memory)
            rows = s.exec(stmt).all()
            for row in rows:
                if kinds and row.kind not in kinds:
                    continue
                m_tokens = _tokens(row.subject + " " + row.body + " " + (row.keywords or ""))
                overlap = len(q_tokens & m_tokens)
                if overlap <= 0:
                    continue
                score = float(overlap) + _recency_boost(row.last_used)
                score += min(row.use_count, 5) * 0.1
                scored.append((score, row))

            scored.sort(key=lambda t: t[0], reverse=True)
            top = scored[:k]

            out, ids = [], []
            for _, r in top:
                out.append({"id": r.id, "kind": r.kind, "subject": r.subject,
                            "body": r.body, "source": r.source})
                ids.append(r.id)

            if reinforce and ids:
                for r in rows:
                    if r.id in ids:
                        r.use_count += 1
                        r.last_used = _now()
                        s.add(r)
        return out
    except Exception as e:  # pragma: no cover
        log.warning(f"recall failed: {e}")
        return []


def format_for_prompt(memories: list[dict]) -> str:
    """Render recalled memories as a compact prompt block (or '' if none)."""
    if not memories:
        return ""
    lines = ["RELEVANT MEMORY (things JARVIS already knows — use if helpful):"]
    for m in memories:
        label = f"[{m['kind']}] " + (f"{m['subject']}: " if m.get("subject") else "")
        lines.append(f"  - {label}{m['body']}")
    return "\n".join(lines)


def relevant_block(query: str, *, k: int = 5) -> str:
    """Convenience: recall + format in one call. '' if nothing relevant."""
    return format_for_prompt(recall(query, k=k))


# ── Maintenance ───────────────────────────────────────────────
def prune(max_age_days: int = 120, min_use: int = 1) -> int:
    """Drop memories that are BOTH rarely used AND stale; enforce the hard cap."""
    removed = 0
    cutoff = _now() - timedelta(days=max_age_days)
    try:
        with session_scope() as s:
            rows = s.exec(select(Memory)).all()
            survivors = []
            for r in rows:
                # Never auto-prune durable facts/entities the user taught us; only
                # transient episodes/summaries expire on age.
                expirable = r.kind in ("episode", "summary")
                if expirable and r.use_count < min_use and _aware(r.last_used) < cutoff:
                    s.delete(r)
                    removed += 1
                else:
                    survivors.append(r)

            if len(survivors) > _MAX_MEMORIES:
                survivors.sort(key=lambda r: (r.use_count, _aware(r.last_used)))
                for r in survivors[: len(survivors) - _MAX_MEMORIES]:
                    s.delete(r)
                    removed += 1
        if removed:
            log.info(f"🧠 Pruned {removed} memory(ies)")
    except Exception as e:  # pragma: no cover
        log.warning(f"memory prune failed: {e}")
    return removed


def count() -> int:
    try:
        with session_scope() as s:
            return len(s.exec(select(Memory)).all())
    except Exception:
        return 0
