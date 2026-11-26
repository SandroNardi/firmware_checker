"""Audit lines for write actions, written to application.log through the app logger."""

from __future__ import annotations

import logging

from app import keyholder

log = logging.getLogger("fwcc.audit")


def record(action: str, **fields) -> str:
    parts = " ".join(f"{name}={_clean(value)}" for name, value in fields.items())
    line = keyholder.redact(f"AUDIT {action} {parts}".strip())
    log.warning(line)
    return line


def _clean(value) -> str:
    text = str(value if value is not None else "")
    text = text.replace("\n", " ").replace("\r", " ").replace('"', "'")
    return f'"{text}"' if (" " in text or not text) else text
