"""
JARVIS — Webmail reader (browser-session, no IMAP)

You're already logged into your mail in the browser, so JARVIS shouldn't need
IMAP app-passwords. This opens mail in a PERSISTENT browser profile (a dedicated
JARVIS Chrome profile): you sign in ONCE and the session sticks, so every future
read is already authenticated. It then reads recent messages — or a specific
email — straight from the page as TEXT, ready to summarise or turn into a report.

Works for Gmail, Outlook, Proton and Yahoo (and any URL you pass). Extraction
tries provider-specific selectors first, then falls back to the page's text, so
it keeps working even when a provider tweaks its DOM.

Everything degrades gracefully and never raises into the caller.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path

log = logging.getLogger("jarvis.webmail")

PROVIDERS = {
    "gmail": "https://mail.google.com/mail/u/0/#inbox",
    "outlook": "https://outlook.office.com/mail/",
    "office365": "https://outlook.office.com/mail/",
    "proton": "https://mail.proton.me/u/0/inbox",
    "protonmail": "https://mail.proton.me/u/0/inbox",
    "yahoo": "https://mail.yahoo.com/d/folders/1",
}

_PROFILE_DIR = Path(
    os.getenv("JARVIS_BROWSER_PROFILE", str(Path.home() / ".jarvis" / "browser-profile"))
)

_pw = None
_ctx = None


def resolve_url(provider: str) -> str | None:
    """Map a provider name (or pass-through URL) to a mailbox URL."""
    p = (provider or "gmail").strip().lower()
    if p.startswith(("http://", "https://")):
        return p
    return PROVIDERS.get(p)


async def _get_context(headless: bool = False):
    """Launch (once) a persistent, logged-in browser context and reuse it."""
    global _pw, _ctx
    if _ctx is not None:
        return _ctx
    from playwright.async_api import async_playwright
    _pw = await async_playwright().start()
    _PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    try:
        _ctx = await _pw.chromium.launch_persistent_context(
            str(_PROFILE_DIR), headless=headless, channel="chrome",
            args=["--no-first-run", "--no-default-browser-check"],
        )
    except Exception:
        # Chrome channel not available — fall back to bundled Chromium.
        _ctx = await _pw.chromium.launch_persistent_context(
            str(_PROFILE_DIR), headless=headless,
            args=["--no-first-run", "--no-default-browser-check"],
        )
    return _ctx


async def _extract_list(page, provider: str, limit: int) -> str:
    """Pull a compact list of recent messages as text."""
    prov = (provider or "").lower()
    try:
        if prov == "gmail":
            rows = await page.eval_on_selector_all(
                "tr.zA",
                """(els, limit) => els.slice(0, limit).map(r => {
                    const q = s => (r.querySelector(s)?.innerText || '').trim();
                    return {
                        sender: q('.yW'),
                        subject: q('.y6'),
                        snippet: q('.y2'),
                        unread: r.classList.contains('zE'),
                    };
                })""",
                limit,
            )
            if rows:
                return "\n".join(
                    f"{'●' if x['unread'] else '○'} {x['sender']} — {x['subject']}"
                    + (f": {x['snippet']}" if x['snippet'] else "")
                    for x in rows
                )
    except Exception as e:
        log.debug(f"structured extract failed ({provider}): {e}")

    # Robust fallback: the inbox region's visible text (Claude can parse it).
    try:
        body = await page.inner_text("body")
        return (body or "").strip()[:5000]
    except Exception:
        return ""


async def read_webmail(provider: str = "gmail", limit: int = 15) -> str:
    """Read recent messages from a webmail inbox as text (browser session)."""
    url = resolve_url(provider)
    if not url:
        return f"Unknown mail provider '{provider}'. Known: {', '.join(sorted(PROVIDERS))}, or pass a full URL."
    try:
        ctx = await _get_context()
        page = ctx.pages[0] if ctx.pages else await ctx.new_page()
        await page.goto(url, wait_until="domcontentloaded", timeout=45000)
        await page.wait_for_timeout(3500)  # let the SPA render
        text = await _extract_list(page, provider, int(limit))
        if not text:
            return ("Couldn't read the inbox yet. If this is the first run, a browser window "
                    "opened — sign in once; the session persists for all future reads.")
        return f"Recent messages in {provider}:\n{text}"
    except Exception as e:
        return (f"Webmail read failed: {e}. On first use a browser opens — sign in once and "
                f"the login is remembered.")


async def open_email(provider: str = "gmail", query: str = "") -> str:
    """Open a specific email (Gmail: search `query`, open the top hit) and read its body."""
    url = resolve_url(provider)
    if not url:
        return f"Unknown mail provider '{provider}'."
    try:
        ctx = await _get_context()
        page = ctx.pages[0] if ctx.pages else await ctx.new_page()
        if (provider or "").lower() == "gmail" and query:
            import urllib.parse
            search = "https://mail.google.com/mail/u/0/#search/" + urllib.parse.quote(query)
            await page.goto(search, wait_until="domcontentloaded", timeout=45000)
            await page.wait_for_timeout(2500)
            try:
                await page.click("tr.zA", timeout=6000)
                await page.wait_for_timeout(2000)
                body = await page.inner_text("div.a3s")  # Gmail message body
                if body:
                    return f"Email ({query}):\n{body.strip()[:6000]}"
            except Exception:
                pass
        # Generic fallback
        await page.goto(url, wait_until="domcontentloaded", timeout=45000)
        await page.wait_for_timeout(3000)
        body = await page.inner_text("body")
        return (body or "").strip()[:6000] or "Could not read the email body."
    except Exception as e:
        return f"Open-email failed: {e}"


async def close_webmail() -> None:
    global _pw, _ctx
    try:
        if _ctx is not None:
            await _ctx.close()
    except Exception:
        pass
    try:
        if _pw is not None:
            await _pw.stop()
    except Exception:
        pass
    _ctx = None
    _pw = None
