"""
JARVIS — Contact resolver (handles misheard / transliterated names)

Speech-to-text writes Serbian names phonetically in English (e.g. you say
"Filip Nikodijević", Whisper writes "Philip Nikodynovich"). This fuzzy-matches an
approximate name against the user's saved contacts, normalizing diacritics and
common Serbian↔English phonetic swaps, so the apprentice can recover the real
person + how to reach them.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from difflib import SequenceMatcher

from user_profile import get_profile

log = logging.getLogger("jarvis.contacts")

# Common Serbian↔English phonetic equivalences (applied after diacritic strip).
_PHON = [
    ("ph", "f"), ("tch", "c"), ("tsch", "c"), ("sch", "s"),
    ("ch", "c"), ("sh", "s"), ("zh", "z"), ("kh", "h"),
    ("dj", "d"), ("dz", "d"), ("y", "i"), ("w", "v"),
    ("ck", "k"), ("x", "ks"),
]


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c))  # strip accents
    s = s.lower()
    for a, b in _PHON:
        s = s.replace(a, b)
    s = re.sub(r"(.)\1+", r"\1", s)      # collapse doubled letters
    s = re.sub(r"[^a-z0-9 ]+", " ", s)   # drop punctuation
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _score(query: str, name: str) -> float:
    q, n = _norm(query), _norm(name)
    if not q or not n:
        return 0.0
    overall = SequenceMatcher(None, q, n).ratio()
    # token-level best match (handles first-name-only or reordered names)
    qt, nt = q.split(), n.split()
    tok = 0.0
    for a in qt:
        best = max((SequenceMatcher(None, a, b).ratio() for b in nt), default=0.0)
        tok += best
    tok = tok / max(len(qt), 1)
    return max(overall, tok)


def find_contact(query: str, limit: int = 3) -> str:
    """Return the best-matching saved contacts for an approximate/misheard name."""
    contacts = get_profile().get("contacts", []) or []
    if not contacts:
        return ("No saved contacts yet. Ask the user for the person's correct name/email, or type the first name "
                "into the app's search box and pick from the autocomplete. Then confirm before sending.")

    scored = []
    for c in contacts:
        name = c.get("name", "")
        s = _score(query, name)
        # also consider notes/aliases if present
        if c.get("notes"):
            s = max(s, _score(query, c["notes"]))
        scored.append((s, c))
    scored.sort(key=lambda x: x[0], reverse=True)

    top = [(s, c) for s, c in scored if s >= 0.55][:limit]
    if not top:
        return (f"No confident match for '{query}' in saved contacts. Best guess: "
                f"{scored[0][1].get('name','?')} ({scored[0][0]:.0%}). Confirm with the user or search the app by first name.")

    lines = [f"Matches for '{query}':"]
    for s, c in top:
        reach = ", ".join(x for x in [
            (f"email: {c['email']}" if c.get("email") else ""),
            (f"phone: {c['phone']}" if c.get("phone") else ""),
            (f"({c['relation']})" if c.get("relation") else ""),
        ] if x)
        lines.append(f"  • {c.get('name','?')} — {s:.0%} match {(' — ' + reach) if reach else ''}")
    lines.append("Use the exact name above when searching the app, and confirm before sending.")
    return "\n".join(lines)
