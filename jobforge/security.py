"""Secret storage and PII redaction.

Master key resolution order:
  1. macOS Keychain (service "jobforge", account "master-key")
  2. ~/.jobforge/keys/master.key (0600)

Portal credentials are encrypted with Fernet and written to
~/.jobforge/secrets/<portal>.enc. They are never stored in SQLite and never
sent to an LLM.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

from .config import KEY_FILE, SECRETS_DIR, ensure_home

KEYCHAIN_SERVICE = "jobforge"
KEYCHAIN_ACCOUNT = "master-key"


def _keychain_get() -> bytes | None:
    if os.uname().sysname != "Darwin":
        return None
    try:
        out = subprocess.run(
            ["security", "find-generic-password", "-s", KEYCHAIN_SERVICE, "-a", KEYCHAIN_ACCOUNT, "-w"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if out.returncode == 0 and out.stdout.strip():
            return out.stdout.strip().encode()
    except (OSError, subprocess.SubprocessError):
        pass
    return None


def _keychain_set(key: bytes) -> bool:
    if os.uname().sysname != "Darwin":
        return False
    try:
        res = subprocess.run(
            ["security", "add-generic-password", "-U", "-s", KEYCHAIN_SERVICE,
             "-a", KEYCHAIN_ACCOUNT, "-w", key.decode()],
            capture_output=True,
            text=True,
            timeout=10,
        )
        return res.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _file_get() -> bytes | None:
    if KEY_FILE.exists():
        value = KEY_FILE.read_bytes().strip()
        return value or None
    return None


def _file_set(key: bytes) -> None:
    KEY_FILE.parent.mkdir(parents=True, exist_ok=True)
    KEY_FILE.write_bytes(key)
    try:
        KEY_FILE.chmod(0o600)
    except OSError:
        pass


def get_key() -> bytes:
    ensure_home()
    key = _keychain_get() or _file_get()
    if key:
        return key
    key = Fernet.generate_key()
    if not _keychain_set(key):
        _file_set(key)
    return key


def _box() -> Fernet:
    return Fernet(get_key())


def encrypt(text: str) -> str:
    return _box().encrypt(text.encode()).decode()


def decrypt(token: str) -> str:
    try:
        return _box().decrypt(token.encode()).decode()
    except InvalidToken as exc:  # pragma: no cover - key rotation / corruption
        raise RuntimeError("Unable to decrypt secret (master key changed?)") from exc


def store_credential(portal: str, data: dict) -> Path:
    ensure_home()
    path = SECRETS_DIR / f"{portal}.enc"
    path.write_text(encrypt(json.dumps(data)))
    try:
        path.chmod(0o600)
    except OSError:
        pass
    return path


def load_credential(portal: str) -> dict | None:
    path = SECRETS_DIR / f"{portal}.enc"
    if not path.exists():
        return None
    try:
        return json.loads(decrypt(path.read_text()))
    except (OSError, json.JSONDecodeError, RuntimeError):
        return None


def delete_credential(portal: str) -> bool:
    path = SECRETS_DIR / f"{portal}.enc"
    if path.exists():
        path.unlink()
        return True
    return False


# --------------------------------------------------------------- redaction
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_PHONE = re.compile(r"(?<!\d)(?:\+?\d[\d\s().-]{7,}\d)(?!\d)")
_SSN = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
_URL = re.compile(r"https?://\S+")


def redact(text: str) -> str:
    """Strip direct identifiers before any external LLM call."""
    text = _EMAIL.sub("[email]", text)
    text = _SSN.sub("[ssn]", text)
    text = _PHONE.sub("[phone]", text)
    text = _URL.sub("[url]", text)
    return text
