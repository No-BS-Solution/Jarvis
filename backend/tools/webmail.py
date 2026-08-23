"""
JARVIS — Webmail reader (browser-session, no IMAP)

You're already logged into your mail in the browser, so JARVIS reads it there.
It uses a PERSISTENT browser profile (sign in once, stays logged in) and can:

  • check MULTIPLE providers in one go (Gmail + Outlook + …) — "check all email",
  • read the UNREAD count from the sidebar,
  • OPEN the first N unread messages and read their full bodies, so summaries are
    precise (not just inbox-row snippets).

Selectors are best-effort per provider with a text fallback, so it keeps working
even when a provider tweaks its DOM. Everything degrades gracefully and never
raises into the caller.
"""

from __future__ import annotations

import logging
import os
import re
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

# When the user says "check all email", check these (in order).
DEFAULT_PROVIDERS = ["gmail", "outlook"]

_MAX_OPEN_CAP = 8       # never open more than this per mailbox (cost/time guard)
_BODY_CHARS = 1200      # per-email body length kept for the summary

_PROFILE_DIR = Path(
    os.getenv("JARVIS_BROWSER_PROFILE", str(Path.home() / ".jarvis" / "browser-profile"))
)

_pw = None
_ctx = None


def resolve_url(provider: str) -> str | None:
    p = (provider or "gmail").strip().lower()
    if p.startswith(("http://", "https://")):
        return p
    return PROVIDERS.get(p)


async def _get_context(headless: bool = False):
    global _pw, _ctx
    if _ctx is not None:
        return _ctx
    from playwright.async_api import async_playwright
    _pw = await async_playwright().start()
    _PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    args = ["--no-first-run", "--no-default-browser-check"]
    try:
        _ctx = await _pw.chromium.launch_persistent_context(str(_PROFILE_DIR), headless=headless, channel="chrome", args=args)
    except Exception:
        _ctx = await _pw.chromium.launch_persistent_context(str(_PROFILE_DIR), headless=headless, args=args)
    return _ctx


async def _text(page, selector: str) -> str:
    try:
        el = await page.query_selector(selector)
        if el:
            return (await el.inner_text()).strip()
    except Exception:
        pass
    return ""


# ── Gmail ─────────────────────────────────────────────────────
async def _gmail_check(page, url, open_count):
    await page.goto(url, wait_until="domcontentloaded", timeout=45000)
    await page.wait_for_timeout(3500)

    # Unread count from the Inbox item in the left menu (aria-label like "Inbox, 5 unread").
    unread = None
    try:
        el = await page.query_selector("a[aria-label*='Inbox'], div[role='navigation'] a[href*='#inbox']")
        if el:
            al = (await el.get_attribute("aria-label")) or (await el.inner_text()) or ""
            m = re.search(r"(\d[\d,]*)\s*unread", al, re.I) or re.search(r"Inbox[^\d]*(\d[\d,]*)", al)
            if m:
                unread = int(m.group(1).replace(",", ""))
    except Exception:
        pass

    overview = await _extract_list(page, "gmail", 15)

    n = _effective_open(open_count, unread)
    details = []
    for i in range(n):
        rows = await page.query_selector_all("tr.zA.zE") or await page.query_selector_all("tr.zA")
        if i >= len(rows):
            break
        try:
            await rows[i].click()
            await page.wait_for_timeout(1600)
            sender = await _text(page, ".gD") or await _text(page, "span.qu .gD")
            subject = await _text(page, "h2.hP")
            body = await _text(page, "div.a3s")
            details.append(f"• From {sender or '?'} — {subject or '(no subject)'}\n{(body or '').strip()[:_BODY_CHARS]}")
            await page.goto(url, wait_until="domcontentloaded", timeout=30000)
            await page.wait_for_timeout(1400)
        except Exception:
            break
    return unread, overview, details


# ── Generic (Outlook / Proton / Yahoo) ────────────────────────
async def _generic_check(page, provider, url, open_count):
    await page.goto(url, wait_until="domcontentloaded", timeout=45000)
    await page.wait_for_timeout(4000)

    # Unread count from any sidebar "Inbox N" label.
    unread = None
    try:
        body_txt = await page.inner_text("body")
        m = re.search(r"Inbox\s*\n?\s*(\d[\d,]*)", body_txt) or re.search(r"Inbox[^\d]{0,6}(\d[\d,]*)\s*unread", body_txt, re.I)
        if m:
            unread = int(m.group(1).replace(",", ""))
    except Exception:
        pass

    overview = (await _text(page, "body"))[:2500]

    n = _effective_open(open_count, unread)
    details = []
    row_sel = "[role='option'], div[aria-label][tabindex]"
    for i in range(n):
        opts = await page.query_selector_all(row_sel)
        if i >= len(opts):
            break
        try:
            await opts[i].click()
            await page.wait_for_timeout(1800)
            pane = ("[role='document']", "[aria-label*='Message body']", "[aria-label*='Reading']", "div[role='main']")
            txt = ""
            for sel in pane:
                txt = await _text(page, sel)
                if txt:
                    break
            details.append((txt or "").strip()[:_BODY_CHARS])
        except Exception:
            break
    return unread, overview, details


def _effective_open(open_count, unread):
    """How many to open: explicit count, else the detected unread count, capped."""
    if open_count and open_count > 0:
        return min(open_count, _MAX_OPEN_CAP)
    if unread and unread > 0:
        return min(unread, _MAX_OPEN_CAP)
    return 3


async def _extract_list(page, provider, limit):
    prov = (provider or "").lower()
    try:
        if prov == "gmail":
            rows = await page.eval_on_selector_all(
                "tr.zA",
                """(els, limit) => els.slice(0, limit).map(r => {
                    const q = s => (r.querySelector(s)?.innerText || '').trim();
                    return { sender: q('.yW'), subject: q('.y6'), snippet: q('.y2'), unread: r.classList.contains('zE') };
                })""",
                limit,
            )
            if rows:
                return "\n".join(
                    f"{'●' if x['unread'] else '○'} {x['sender']} — {x['subject']}"
                    + (f": {x['snippet']}" if x['snippet'] else "")
                    for x in rows
                )
    except Exception:
        pass
    try:
        return (await page.inner_text("body")).strip()[:2500]
    except Exception:
        return ""


# ── Public API ────────────────────────────────────────────────
async def check_one(provider: str, open_count: int = 0) -> str:
    """Check one mailbox: unread count + overview + full bodies of the first unread."""
    url = resolve_url(provider)
    if not url:
        return f"[{provider}] unknown provider."
    try:
        ctx = await _get_context()
        page = ctx.pages[0] if ctx.pages else await ctx.new_page()
        if (provider or "").lower() == "gmail":
            unread, overview, details = await _gmail_check(page, url, open_count)
        else:
            unread, overview, details = await _generic_check(page, provider, url, open_count)

        head = f"=== {provider.upper()} ===\n"
        head += f"Unread: {unread}\n" if unread is not None else ""
        parts = [head + "Inbox overview:\n" + (overview or "(could not read)")]
        if details:
            parts.append("\nOpened messages (full detail):\n" + "\n\n".join(details))
        return "\n".join(parts)
    except Exception as e:
        return (f"[{provider}] read failed: {e}. On first use a browser opens — sign in once; "
                f"the session persists for future reads.")


async def read_webmail(provider: str = "all", open_count: int = 0) -> str:
    """Check email. provider='all' checks Gmail + Outlook (+ any known name/URL).

    Reads the unread count from each mailbox's sidebar and OPENS the first unread
    messages (that many, capped) to read full bodies for precise summaries.
    """
    prov = (provider or "all").strip().lower()
    if prov in ("all", "*", "everything"):
        targets = DEFAULT_PROVIDERS
    else:
        targets = [prov]

    results = []
    for p in targets:
        results.append(await check_one(p, open_count))
    return "\n\n".join(results)


async def open_email(provider: str = "gmail", query: str = "") -> str:
    """Open ONE specific email (Gmail: search `query`, open the top hit) and read its body."""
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
                body = await _text(page, "div.a3s")
                if body:
                    return f"Email ({query}):\n{body.strip()[:6000]}"
            except Exception:
                pass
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
