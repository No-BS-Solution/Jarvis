"""
JARVIS — Fast-path tools

Common tasks done with zero screenshots: open a URL straight in the user's
default browser, or play a YouTube video by resolving the first search result
headlessly and opening its watch page (which autoplays).
"""

from __future__ import annotations

import json
import logging
import re
import webbrowser
from urllib.parse import quote_plus, urlparse

import httpx

log = logging.getLogger("jarvis.fast_paths")

_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")
_FIRST_VIDEO = re.compile(r'"videoRenderer":\{"videoId":"([\w-]{11})"')
_TITLE = re.compile(r'"title":\{"runs":\[\{"text":"((?:[^"\\]|\\.)*)"')


# App deep links that open straight to the right screen in one call. Allow-listed
# because the model's URL is untrusted: no file:, javascript:, shell: etc.
_APP_SCHEMES = {"mailto", "msteams", "spotify", "ms-settings"}


def _normalize(url: str) -> str | None:
    url = (url or "").strip()
    if url.startswith("www."):
        url = "https://" + url
    p = urlparse(url)
    if p.scheme in ("http", "https"):
        return url if p.netloc else None
    return url if p.scheme in _APP_SCHEMES else None


def open_url(url: str) -> str:
    safe = _normalize(url)
    if not safe:
        return f"Refused to open '{url}': only http(s) and {', '.join(sorted(_APP_SCHEMES))}: links are allowed."
    webbrowser.open(safe, new=2)  # non-http schemes go to their registered app (Teams, Spotify…)
    return f"Opened {safe}."


def first_video(html: str) -> tuple[str, str] | None:
    """(video_id, title) of the first real result on a YouTube results page (ads/shorts skipped)."""
    m = _FIRST_VIDEO.search(html)
    if not m:
        return None
    t = _TITLE.search(html, m.end(), m.end() + 4000)
    try:
        title = json.loads(f'"{t.group(1)}"') if t else ""
    except ValueError:
        title = ""
    return m.group(1), title


async def play_youtube(query: str) -> str:
    query = (query or "").strip()
    if not query:
        return "No query given."
    results_url = f"https://www.youtube.com/results?search_query={quote_plus(query)}"
    try:
        async with httpx.AsyncClient(timeout=6, follow_redirects=True) as client:
            r = await client.get(results_url, headers={"User-Agent": _UA, "Accept-Language": "en-US,en;q=0.9"},
                                 cookies={"SOCS": "CAI", "CONSENT": "YES+"})  # skip the EU cookie wall
        hit = first_video(r.text)
    except Exception as e:
        log.warning(f"YouTube lookup failed ({e}); opening results page")
        hit = None
    if hit:
        vid, title = hit
        webbrowser.open(f"https://www.youtube.com/watch?v={vid}", new=2)
        return f"Playing on YouTube: {title or vid} (https://www.youtube.com/watch?v={vid}). It autoplays — done."
    webbrowser.open(results_url, new=2)
    return (f"Opened YouTube search results for '{query}' but couldn't pick the first video headlessly. "
            "Click the first result to play it.")
