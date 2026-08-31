"""
JARVIS — Gmail Tool (Read-Only)

Reads unread emails from Gmail using the Gmail API.
Read-only — no sending capability.
"""

from __future__ import annotations

import asyncio
import base64
import logging
from pathlib import Path
from typing import Optional

log = logging.getLogger("jarvis.tools.email")

# Reuse the same credentials / token paths as calendar
_CREDS_DIR = Path(__file__).resolve().parent.parent
_CREDENTIALS_FILE = _CREDS_DIR / "credentials.json"
_TOKEN_FILE_GMAIL = _CREDS_DIR / "token_gmail.json"

SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]


def _get_gmail_service():
    """Build and return an authenticated Gmail service."""
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from google.auth.transport.requests import Request
    from googleapiclient.discovery import build

    creds = None

    if _TOKEN_FILE_GMAIL.exists():
        creds = Credentials.from_authorized_user_file(str(_TOKEN_FILE_GMAIL), SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not _CREDENTIALS_FILE.exists():
                raise FileNotFoundError(
                    f"Google credentials not found at {_CREDENTIALS_FILE}. "
                    f"Download credentials.json from Google Cloud Console."
                )
            flow = InstalledAppFlow.from_client_secrets_file(str(_CREDENTIALS_FILE), SCOPES)
            creds = flow.run_local_server(port=0)

        _TOKEN_FILE_GMAIL.write_text(creds.to_json())

    return build("gmail", "v1", credentials=creds)


def _decode_body(payload: dict) -> str:
    """Extract plain text body from Gmail message payload."""
    if payload.get("mimeType") == "text/plain" and payload.get("body", {}).get("data"):
        return base64.urlsafe_b64decode(payload["body"]["data"]).decode("utf-8", errors="replace")

    # Multipart — recurse through parts
    for part in payload.get("parts", []):
        if part.get("mimeType") == "text/plain" and part.get("body", {}).get("data"):
            return base64.urlsafe_b64decode(part["body"]["data"]).decode("utf-8", errors="replace")
        # Check nested parts
        for subpart in part.get("parts", []):
            if subpart.get("mimeType") == "text/plain" and subpart.get("body", {}).get("data"):
                return base64.urlsafe_b64decode(subpart["body"]["data"]).decode("utf-8", errors="replace")

    return "(no plain text body)"


def _plain_body_from_message(msg) -> str:
    """Extract a plain-text body from a stdlib email.message.Message."""
    if msg.is_multipart():
        for part in msg.walk():
            disp = str(part.get("Content-Disposition") or "")
            if part.get_content_type() == "text/plain" and "attachment" not in disp:
                try:
                    return part.get_payload(decode=True).decode(
                        part.get_content_charset() or "utf-8", errors="replace")
                except Exception:
                    continue
        return ""
    try:
        return msg.get_payload(decode=True).decode(
            msg.get_content_charset() or "utf-8", errors="replace")
    except Exception:
        return ""


def _imap_fetch_account(acct: dict, limit: int, sender: Optional[str]) -> str:
    """Read recent UNREAD emails from one IMAP account as text (BODY.PEEK, stays unread)."""
    import imaplib
    import email as emaillib
    from email.header import decode_header, make_header

    try:
        M = imaplib.IMAP4_SSL(acct.get("host", "imap.gmail.com"))
        M.login(acct["user"], acct["password"])
        M.select("INBOX")
        criteria = ["UNSEEN"]
        if sender:
            criteria += ["FROM", sender]
        typ, data = M.search(None, *criteria)
        ids = data[0].split()
        if not ids:
            M.logout()
            return "No unread emails found." + (f" (from:{sender})" if sender else "")

        ids = ids[-limit:][::-1]  # newest first
        lines = [f"📧 Unread emails ({len(ids)}):\n"]
        for mid in ids:
            typ, msg_data = M.fetch(mid, "(BODY.PEEK[])")
            raw = msg_data[0][1]
            msg = emaillib.message_from_bytes(raw)
            subject = str(make_header(decode_header(msg.get("Subject", "(no subject)"))))
            frm = str(make_header(decode_header(msg.get("From", "unknown"))))
            date = msg.get("Date", "")
            body = _plain_body_from_message(msg)
            preview = body[:200].replace("\n", " ").strip()
            if len(body) > 200:
                preview += "…"
            lines += [f"  ── {subject}", f"     From: {frm}", f"     Date: {date}",
                      f"     Preview: {preview}", ""]
        M.logout()
        return "\n".join(lines)
    except Exception as e:
        log.error(f"IMAP error: {e}")
        return (f"Could not read email over IMAP: {e}. "
                "Check JARVIS_IMAP_USER / JARVIS_IMAP_PASSWORD (Gmail needs an App Password).")


_DEMO_INBOX = """📧 DEMO INBOX (no email account connected — showing sample data; connect IMAP for real mail):

  ── Re: Measure project timeline & next milestone
     From: Ana Petrović <ana.pm@clientco.com>
     Preview: Can you confirm the revised delivery date for the dashboard redesign? Leadership is asking for an update before Friday.

  ── PR review requested: token-binder refactor
     From: Haris K. <haris@htecgroup.com>
     Preview: Opened a PR for the Prisma token binder rework — could you review when you get a chance? Not urgent but blocks my next task.

  ── Your Spotify Premium receipt
     From: Spotify <no-reply@spotify.com>
     Preview: Thanks for your payment. Your Premium plan renews on the 28th. This is an automated message.

  ── Payslip for August is available
     From: HR Portal <hr@htecgroup.com>
     Preview: Your August payslip is now available in the portal. No action needed.
"""


async def get_emails(limit: int = 10, sender: Optional[str] = None) -> str:
    """
    Fetch recent unread emails as text. Prefers IMAP (if configured), else Gmail
    API, else a clearly-labeled demo inbox so email skills are runnable/testable.
    """
    from config import cfg

    # Merge UI-managed accounts (Settings) with any env-configured ones, deduped by
    # address. UI accounts win. This is the reliable path — IMAP reads truly-unread
    # mail across every account, no screenshots or step-by-step needed.
    accounts = list(cfg.EMAIL_ACCOUNTS)
    no_password = []   # accounts registered in Settings but missing a usable password
    try:
        from tools.email_accounts import accounts_for_reading
        seen = {a.get("user", "").lower() for a in accounts}
        for a in accounts_for_reading():
            if a.get("user", "").lower() in seen:
                continue
            if a.get("password"):
                accounts.append(a)
            else:
                no_password.append(a.get("label") or a.get("user") or "account")
    except Exception as e:
        log.debug(f"stored email accounts unavailable: {e}")

    if accounts:
        log.info(f"📧 Fetching from {len(accounts)} account(s) (limit={limit}, sender={sender})")
        parts = []
        for a in accounts:
            label = a.get("label", a.get("user", "Account"))
            body = await asyncio.to_thread(_imap_fetch_account, a, limit, sender)
            parts.append(f"===== INBOX: {label} ({a.get('user','')}) =====\n{body}")
        return "\n\n".join(parts)

    # Accounts ARE registered but none has a saved password → IMAP can't run. Say
    # so precisely (this is the usual cause of "why did it open the browser?"),
    # rather than silently falling back to a screenshot read.
    if no_password:
        who = ", ".join(no_password)
        log.info(f"📧 Registered accounts without a saved password: {who}")
        return (
            f"EMAIL_NEEDS_PASSWORD: These mailboxes are added in Settings but have NO saved password so I can't "
            f"read them over IMAP: {who}. Gmail/Outlook need an APP PASSWORD (not the normal login password), with "
            f"2-Step Verification enabled. Ask the user to open Settings → Email accounts and paste an App Password "
            f"for each one, then I'll read all mail instantly and headlessly — no browser needed. Do NOT open a "
            f"browser to work around this; just relay this to the user in one short line."
        )

    # Neither IMAP accounts nor Gmail OAuth configured. Do NOT open a browser or
    # screenshot Gmail — the user has explicitly asked never to do that (it opens
    # duplicate tabs and burns the action budget). Hand back so they connect IMAP.
    if not _CREDENTIALS_FILE.exists():
        log.info("📧 No email API/IMAP configured — handing back (no browser)")
        return (
            "EMAIL_NOT_CONNECTED: No mailbox is set up for headless reading, so I can't check email this turn. "
            "Do NOT open a browser, do NOT open Gmail, and do NOT take screenshots to read mail — the user has "
            "explicitly forbidden that.\n"
            "Hand back to the user in ONE short line: to read email automatically, open Settings → Email accounts "
            "and add each mailbox with an APP PASSWORD (Gmail: a 16-char app password with 2-Step Verification "
            "enabled; not the normal login password). Then I'll read all accounts instantly over IMAP, headlessly.\n"
            "EXCEPTION — business Outlook that can't use IMAP: ONLY if the Outlook DESKTOP app is already open, you "
            "MAY read its unread list by UI AUTOMATION (ui_focus('Outlook') → ui_inspect), token-free — never a "
            "browser, never a screenshot, never sign in."
        )

    def _fetch() -> str:
        try:
            service = _get_gmail_service()

            # Build query
            query_parts = ["is:unread"]
            if sender:
                query_parts.append(f"from:{sender}")
            query = " ".join(query_parts)

            results = service.users().messages().list(
                userId="me",
                q=query,
                maxResults=limit,
            ).execute()

            messages = results.get("messages", [])
            if not messages:
                return "No unread emails found." + (f" (filter: from:{sender})" if sender else "")

            lines = [f"📧 Unread emails ({len(messages)}):\n"]

            for msg_meta in messages:
                msg = service.users().messages().get(
                    userId="me",
                    id=msg_meta["id"],
                    format="full",
                ).execute()

                headers = {h["name"].lower(): h["value"] for h in msg["payload"].get("headers", [])}
                subject = headers.get("subject", "(no subject)")
                from_addr = headers.get("from", "unknown")
                date = headers.get("date", "")

                # Get a preview of the body
                body = _decode_body(msg["payload"])
                preview = body[:200].replace("\n", " ").strip()
                if len(body) > 200:
                    preview += "…"

                lines.append(f"  ── {subject}")
                lines.append(f"     From: {from_addr}")
                lines.append(f"     Date: {date}")
                lines.append(f"     Preview: {preview}")
                lines.append("")

            return "\n".join(lines)

        except FileNotFoundError as e:
            return str(e)
        except Exception as e:
            log.error(f"Gmail error: {e}")
            return f"Error fetching emails: {e}"

    log.info(f"📧 Fetching emails (limit={limit}, sender={sender})")
    return await asyncio.to_thread(_fetch)
