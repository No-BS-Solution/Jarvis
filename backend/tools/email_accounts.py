"""
JARVIS — Email account store

User-managed IMAP mailboxes (added from Settings), stored in the DB with the
password Fernet-encrypted via the credential vault. `get_emails` reads from here
so "check my email" works across every account with no step-by-step screenshotting.

Passwords are never returned by the public listing — only used internally when
actually connecting.
"""

from __future__ import annotations

import logging

from sqlmodel import select

from db.database import session_scope
from db.models import EmailAccount
from credentials.vault import get_fernet

log = logging.getLogger("jarvis.email_accounts")


def _encrypt(pw: str) -> bytes:
    return get_fernet().encrypt((pw or "").encode())


def _decrypt(blob: bytes) -> str:
    try:
        return get_fernet().decrypt(blob).decode()
    except Exception:
        return ""


def list_accounts_public() -> list[dict]:
    """All accounts WITHOUT passwords — safe for the UI/API."""
    with session_scope() as s:
        rows = s.exec(select(EmailAccount)).all()
        return [{"id": r.id, "label": r.label, "host": r.host,
                 "username": r.username, "active": r.active} for r in rows]


def add_account(label: str, host: str, username: str, password: str,
                active: bool = True) -> dict:
    """Create or update (by username) a mailbox. Returns the public dict."""
    username = (username or "").strip()
    host = (host or "imap.gmail.com").strip()
    label = (label or "").strip() or username.split("@")[0] or "Email"
    with session_scope() as s:
        existing = s.exec(select(EmailAccount).where(EmailAccount.username == username)).first()
        if existing:
            existing.label = label
            existing.host = host
            existing.active = active
            if password:  # only replace the password if a new one was supplied
                existing.encrypted_password = _encrypt(password)
            s.add(existing)
            s.flush()
            r = existing
        else:
            r = EmailAccount(label=label, host=host, username=username,
                             encrypted_password=_encrypt(password), active=active)
            s.add(r)
            s.flush()
        out = {"id": r.id, "label": r.label, "host": r.host,
               "username": r.username, "active": r.active}
    log.info(f"📧 Saved email account: {username} ({host})")
    return out


def set_active(account_id: str, active: bool) -> bool:
    with session_scope() as s:
        r = s.get(EmailAccount, account_id)
        if not r:
            return False
        r.active = active
        s.add(r)
    return True


def delete_account(account_id: str) -> bool:
    with session_scope() as s:
        r = s.get(EmailAccount, account_id)
        if not r:
            return False
        s.delete(r)
    return True


def accounts_for_reading() -> list[dict]:
    """Active accounts WITH decrypted passwords — for internal IMAP use only."""
    with session_scope() as s:
        rows = s.exec(select(EmailAccount).where(EmailAccount.active == True)).all()  # noqa: E712
        return [{"label": r.label, "host": r.host, "user": r.username,
                 "password": _decrypt(r.encrypted_password)} for r in rows]


def test_account(host: str, username: str, password: str) -> dict:
    """Try an IMAP login so the user gets immediate feedback in Settings."""
    import imaplib
    try:
        M = imaplib.IMAP4_SSL((host or "imap.gmail.com").strip())
        M.login((username or "").strip(), password or "")
        M.select("INBOX")
        M.logout()
        return {"ok": True, "message": "Connected successfully."}
    except Exception as e:
        msg = str(e)
        if "Application-specific password required" in msg or "AUTHENTICATIONFAILED" in msg:
            msg = ("Login failed. For Gmail you must use a 16-char App Password (not your normal "
                   "password), with 2-Step Verification enabled.")
        return {"ok": False, "message": msg}
