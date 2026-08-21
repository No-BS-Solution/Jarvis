"""
JARVIS — Learned Playbook

A store of small, reusable lessons JARVIS picks up over time: how the user got it
unstuck, a procedure demonstrated in Shadow Mode, or a manually-entered tip. Rather
than one giant always-injected blob, lessons are retrieved by RELEVANCE to the
current task (keyword + app-tag match) so only a few pertinent ones ever hit the
prompt. Every retrieval bumps a usage counter; rarely-used, stale lessons are
pruned. Frequently-used clusters can later be promoted into named skills.

Storage is the `Lesson` SQLModel table. Everything here is best-effort and never
raises into the caller — learning must never break a task.
"""

from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta, timezone

from sqlmodel import select

from db.database import session_scope
from db.models import Lesson

log = logging.getLogger("jarvis.playbook")

# Apps we care to tag/boost on — matching one in both the query and a lesson is a
# strong relevance signal ("this lesson is about the app I'm in right now").
_KNOWN_APPS = [
    "figma", "teams", "outlook", "gmail", "chrome", "edge", "notion", "slack",
    "excel", "word", "powerpoint", "notepad", "explorer", "calendar", "claude",
    "spotify", "vscode", "code", "jira", "confluence", "browser",
]

_STOP = {
    "the", "a", "an", "and", "or", "to", "of", "in", "on", "for", "with", "is",
    "it", "this", "that", "your", "you", "i", "me", "my", "we", "do", "does",
    "then", "into", "from", "at", "by", "as", "be", "are", "was", "will", "can",
    "click", "open", "use", "go", "get", "step", "task", "want", "need", "please",
}

_MAX_LESSONS = 400  # hard cap; oldest-least-used evicted beyond this


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _tokens(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", (text or "").lower())
    return {w for w in words if len(w) >= 3 and w not in _STOP}


def _apps_in(text: str) -> set[str]:
    low = (text or "").lower()
    return {a for a in _KNOWN_APPS if a in low}


def _aware(dt: datetime | None) -> datetime:
    if dt is None:
        return _now()
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


# ── Capture ───────────────────────────────────────────────────
def add_lesson(situation: str, fix: str, *, tags: str = "", source: str = "ask_human",
               skill_id: str | None = None) -> str | None:
    """Save a lesson. If a very similar one exists, update it instead of duplicating.

    Returns the lesson id, or None on failure / empty input.
    """
    situation = (situation or "").strip()
    fix = (fix or "").strip()
    if not situation or not fix:
        return None

    # Auto-derive app tags from the text if none were supplied.
    if not tags:
        found = _apps_in(situation) | _apps_in(fix)
        tags = " ".join(sorted(found))

    try:
        sit_tokens = _tokens(situation)
        with session_scope() as s:
            # Dedupe: high token overlap with an existing lesson from the same source.
            best, best_overlap = None, 0.0
            for row in s.exec(select(Lesson)).all():
                other = _tokens(row.situation)
                if not other:
                    continue
                overlap = len(sit_tokens & other) / max(1, len(sit_tokens | other))
                if overlap > best_overlap:
                    best, best_overlap = row, overlap
            if best is not None and best_overlap >= 0.6:
                best.fix = fix
                best.last_used = _now()
                if tags:
                    best.tags = " ".join(sorted(set((best.tags or "").split()) | set(tags.split())))
                if skill_id and not best.skill_id:
                    best.skill_id = skill_id
                s.add(best)
                s.flush()
                log.info(f"📘 Updated lesson: {best.situation[:60]}")
                return best.id

            lesson = Lesson(situation=situation, fix=fix, tags=tags,
                            source=source, skill_id=skill_id)
            s.add(lesson)
            s.flush()
            lid = lesson.id
        log.info(f"📘 Learned: '{situation[:60]}' -> '{fix[:60]}'")
        return lid
    except Exception as e:  # pragma: no cover
        log.warning(f"add_lesson failed: {e}")
        return None


# ── Retrieval ─────────────────────────────────────────────────
def retrieve(query: str, *, app: str | None = None, skill_id: str | None = None,
             k: int = 4, reinforce: bool = True) -> list[dict]:
    """Return up to k lessons most relevant to `query` (and current app/skill).

    Scoring = shared keyword count + app-tag match (+3) + same-skill (+2) + small
    usage/recency nudges. Only lessons clearing a minimal bar are returned.
    """
    q_tokens = _tokens(query)
    q_apps = _apps_in(query) | _apps_in(app or "")
    try:
        scored: list[tuple[float, object]] = []
        with session_scope() as s:
            rows = s.exec(select(Lesson)).all()
            for row in rows:
                l_tokens = _tokens(row.situation + " " + row.fix + " " + (row.tags or ""))
                l_apps = set((row.tags or "").split()) | _apps_in(row.situation)
                score = float(len(q_tokens & l_tokens))
                if q_apps & l_apps:
                    score += 3.0
                if skill_id and row.skill_id == skill_id:
                    score += 2.0
                if score <= 0:
                    continue
                score += min(row.use_count, 5) * 0.1  # gently favor proven lessons
                scored.append((score, row))

            # Require a real signal: an app/skill match, or >=2 shared keywords.
            scored = [(sc, r) for sc, r in scored
                      if sc >= 3.0 or len(q_tokens & _tokens(r.situation + " " + r.fix)) >= 2]
            scored.sort(key=lambda t: t[0], reverse=True)
            top = scored[:k]

            out = []
            ids = []
            for _, r in top:
                out.append({"id": r.id, "situation": r.situation, "fix": r.fix,
                            "tags": r.tags, "use_count": r.use_count})
                ids.append(r.id)

            if reinforce and ids:
                for r in rows:
                    if r.id in ids:
                        r.use_count += 1
                        r.last_used = _now()
                        s.add(r)
        return out
    except Exception as e:  # pragma: no cover
        log.warning(f"playbook.retrieve failed: {e}")
        return []


def format_for_prompt(lessons: list[dict], username: str = "the user") -> str:
    """Render retrieved lessons as a compact prompt block (or '' if none)."""
    if not lessons:
        return ""
    lines = [f"LEARNED FROM {username} (things you were taught before — apply if relevant):"]
    for l in lessons:
        lines.append(f"  - When {l['situation']} → {l['fix']}")
    return "\n".join(lines)


def relevant_block(query: str, *, app: str | None = None, skill_id: str | None = None,
                   k: int = 4, username: str = "the user") -> str:
    """Convenience: retrieve + format in one call. '' if nothing relevant."""
    return format_for_prompt(retrieve(query, app=app, skill_id=skill_id, k=k), username)


# ── Maintenance ───────────────────────────────────────────────
def prune(max_age_days: int = 45, min_use: int = 2) -> int:
    """Delete lessons that are BOTH rarely used AND stale, and enforce the cap.

    A lesson survives if it's been used >= min_use times OR was used recently — so a
    niche-but-recent tip isn't thrown away. Returns how many were removed.
    """
    removed = 0
    cutoff = _now() - timedelta(days=max_age_days)
    try:
        with session_scope() as s:
            rows = s.exec(select(Lesson)).all()
            for r in rows:
                if r.use_count < min_use and _aware(r.last_used) < cutoff:
                    s.delete(r)
                    removed += 1

            # Enforce hard cap: evict least-used, then oldest.
            remaining = [r for r in rows if not (r.use_count < min_use and _aware(r.last_used) < cutoff)]
            if len(remaining) > _MAX_LESSONS:
                remaining.sort(key=lambda r: (r.use_count, _aware(r.last_used)))
                for r in remaining[: len(remaining) - _MAX_LESSONS]:
                    s.delete(r)
                    removed += 1
        if removed:
            log.info(f"📘 Pruned {removed} stale/unused lesson(s)")
    except Exception as e:  # pragma: no cover
        log.warning(f"playbook.prune failed: {e}")
    return removed


def seed_lessons() -> None:
    """Seed a few high-value lessons we've already verified. Idempotent (dedupe)."""
    seeds = [
        ("open Figma or work in a Figma file",
         "Use the installed Figma DESKTOP app: open_application('figma') then ui_focus('Figma'). "
         "Navigate to a page/file by clicking its name with ui_click(window='Figma', target='<name>'). "
         "Do NOT open the Figma website or a browser bookmark, and do NOT log in on the web — the desktop app "
         "is already signed in.", "figma"),
        ("write or add text on the Figma canvas",
         "Click the Text tool via ui_click(window='Figma', target='Text') — do NOT rely on the 'T' keyboard "
         "shortcut, it often doesn't register. Then click an EMPTY area of the canvas, type the text, and press "
         "Escape to commit.", "figma"),
    ]
    for situation, fix, tags in seeds:
        add_lesson(situation, fix, tags=tags, source="manual")


def count() -> int:
    try:
        with session_scope() as s:
            return len(s.exec(select(Lesson)).all())
    except Exception:
        return 0
