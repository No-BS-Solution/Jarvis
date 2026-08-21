"""
JARVIS Worker OS — Credential Vault

Symmetric encryption (Fernet) for per-worker app credentials. The key lives in
JARVIS_VAULT_KEY. On first run, if no key exists, one is generated and appended
to the project .env — the user MUST back this up, or stored credentials become
unrecoverable.

Plaintext credentials never touch the database or the logs.
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from cryptography.fernet import Fernet

log = logging.getLogger("jarvis.vault")

KEY_ENV = "JARVIS_VAULT_KEY"
_ENV_PATH = Path(__file__).resolve().parent.parent.parent / ".env"

_fernet: Fernet | None = None


def _persist_key(key: str) -> None:
    """Append a freshly generated key to the project .env (created if missing)."""
    try:
        existing = _ENV_PATH.read_text(encoding="utf-8") if _ENV_PATH.exists() else ""
        if KEY_ENV not in existing:
            sep = "" if existing.endswith("\n") or not existing else "\n"
            with _ENV_PATH.open("a", encoding="utf-8") as f:
                f.write(f"{sep}{KEY_ENV}={key}\n")
            log.warning(
                "🔐 Generated a new vault key and wrote it to .env — BACK THIS UP. "
                "Losing it makes stored credentials unrecoverable."
            )
    except Exception as e:  # pragma: no cover - best effort
        log.error(f"Could not persist vault key to .env: {e}")


def get_fernet() -> Fernet:
    """Return a cached Fernet instance, generating+persisting a key if needed."""
    global _fernet
    if _fernet is not None:
        return _fernet

    key = os.getenv(KEY_ENV)
    if not key:
        key = Fernet.generate_key().decode()
        os.environ[KEY_ENV] = key
        _persist_key(key)

    _fernet = Fernet(key.encode() if isinstance(key, str) else key)
    return _fernet


def encrypt_credentials(data: dict) -> bytes:
    """Encrypt a dict of credentials to opaque bytes."""
    return get_fernet().encrypt(json.dumps(data).encode())


def decrypt_credentials(encrypted: bytes) -> dict:
    """Decrypt bytes produced by encrypt_credentials back into a dict."""
    return json.loads(get_fernet().decrypt(encrypted).decode())
