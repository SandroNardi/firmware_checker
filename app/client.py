"""Meraki SDK client factory. Calls are made one at a time by the single worker."""

from __future__ import annotations

import threading

import meraki

from app import keyholder

_lock = threading.Lock()
_client = None
_client_generation = -1


def dashboard():
    """Return a DashboardAPI for the active key, rebuilt when the key changes."""
    global _client, _client_generation
    with _lock:
        current = keyholder.generation()
        if _client is None or _client_generation != current:
            _client = meraki.DashboardAPI(
                api_key=keyholder.get_key(),
                suppress_logging=True,
                print_console=False,
                output_log=False,
                maximum_retries=5,
                wait_on_rate_limit=True,
                caller="FirmwareControlCenter/1.0 SandroNardi",
            )
            _client_generation = current
        return _client


def reset() -> None:
    global _client
    with _lock:
        _client = None


def api_error_message(exc) -> str:
    """One sentence for the page. Never includes request headers or the key."""
    status = getattr(exc, "status", None)
    if status == 401:
        return "The API key was rejected (401). Check the key."
    if status == 403:
        return "The API key does not have permission for this action (403). A read-only key cannot cancel upgrades."
    if status == 404:
        return "The Dashboard API returned not found (404) for this resource."
    if status == 429:
        return "The Dashboard API rate limit was reached. Try again shortly."
    message = getattr(exc, "message", None)
    if isinstance(message, dict):
        errors = message.get("errors")
        if errors:
            return keyholder.redact("; ".join(str(item) for item in errors))[:300]
    return f"The Dashboard API returned an error ({status or 'unknown'})."
