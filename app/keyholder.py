"""The only place the Dashboard API key lives.

The key comes from the MERAKI_API environment variable or from a value pasted
in the page. A pasted key is held in process memory and dropped on exit.
"""

from __future__ import annotations

import logging
import os
import re
import threading

ENV_NAME = "MERAKI_API"
_KEY_SHAPE = re.compile(r"^[0-9a-fA-F]{40}$")
_KEY_ANYWHERE = re.compile(r"\b[0-9a-fA-F]{40}\b")

_lock = threading.Lock()
_pasted: str | None = None
_generation = 0


def _env_key() -> str:
    return os.getenv(ENV_NAME, "").strip()


def has_key() -> bool:
    with _lock:
        if _pasted:
            return True
    return bool(_env_key())


def key_source() -> str:
    """Return 'paste', 'env', or '' when no key is available."""
    with _lock:
        if _pasted:
            return "paste"
    return "env" if _env_key() else ""


def generation() -> int:
    """Increase each time the active key changes, so the client can be rebuilt."""
    with _lock:
        return _generation


def set_pasted_key(raw) -> None:
    global _pasted, _generation
    key = str(raw or "").strip()
    if not _KEY_SHAPE.fullmatch(key):
        raise ValueError("The API key must be 40 hexadecimal characters.")
    with _lock:
        _pasted = key
        _generation += 1


def clear_pasted_key() -> None:
    global _pasted, _generation
    with _lock:
        _pasted = None
        _generation += 1


def get_key() -> str:
    """Return the active key. A pasted key wins over the environment."""
    with _lock:
        if _pasted:
            return _pasted
    key = _env_key()
    if not key:
        raise PermissionError(f"No API key. Set {ENV_NAME} or paste a key in the page.")
    if not _KEY_SHAPE.fullmatch(key):
        raise ValueError(f"{ENV_NAME} is not a 40-character hexadecimal key.")
    return key


def redact(text: str) -> str:
    return _KEY_ANYWHERE.sub("[redacted]", text)


class RedactFilter(logging.Filter):
    """Replace anything shaped like a Dashboard key before a record is written."""

    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        cleaned = redact(message)
        if cleaned != message:
            record.msg = cleaned
            record.args = None
        return True
