"""JSON route handlers. Each returns (status, payload); server.py does the HTTP plumbing."""

from __future__ import annotations

import logging
import re

import meraki

from app import APP_VERSION, client, collectors, jobs, keyholder, writes
from app.cache import TTL_SECONDS, cache

log = logging.getLogger("fwcc")
_ORG_ID = re.compile(r"^[0-9]{1,20}$")
MAX_ORGS = 50


def _org_id(raw) -> str:
    org_id = str(raw or "").strip()
    if not _ORG_ID.fullmatch(org_id):
        raise ValueError("Organization id is not valid.")
    return org_id


def _need_key():
    if not keyholder.has_key():
        return 401, {"error": f"Paste an API key or set {keyholder.ENV_NAME}."}
    return None


def status(allow_writes: bool):
    return 200, {
        "hasKey": keyholder.has_key(),
        "keySource": keyholder.key_source(),
        "envName": keyholder.ENV_NAME,
        "allowWrites": allow_writes,
        "version": APP_VERSION,
        "cacheTtl": TTL_SECONDS,
    }


def set_key(body: dict):
    key = body.pop("apiKey", None)
    body.clear()
    try:
        keyholder.set_pasted_key(key)
    finally:
        key = None
    client.reset()
    cache.clear()
    log.info("A pasted Dashboard API key is in use for this process only")
    return 200, {"ok": True}


def forget_key():
    keyholder.clear_pasted_key()
    client.reset()
    cache.clear()
    log.info("Pasted key dropped and cache cleared")
    return 200, {"ok": True, "hasKey": keyholder.has_key()}


def organizations():
    missing = _need_key()
    if missing:
        return missing
    orgs = collectors.list_organizations()
    log.info("Organizations visible to the key: %s", len(orgs))
    loaded = {}
    for org in orgs:
        _snap, stored_at = cache.get(org["id"], "snapshot")
        if stored_at:
            loaded[org["id"]] = stored_at
    return 200, {"organizations": orgs, "cachedAt": loaded}


def load(body: dict):
    missing = _need_key()
    if missing:
        return missing
    raw_ids = body.get("orgIds")
    if not isinstance(raw_ids, list) or not raw_ids:
        raise ValueError("Select at least one organization.")
    if len(raw_ids) > MAX_ORGS:
        raise ValueError(f"Select at most {MAX_ORGS} organizations.")
    org_ids = list(dict.fromkeys(_org_id(item) for item in raw_ids))
    force = bool(body.get("force"))
    skip_empty = bool(body.get("skipEmptyNetworks"))
    task_id, started = jobs.start(
        "Loading organizations",
        org_ids,
        lambda progress: collectors.load_orgs(org_ids, force, progress, skip_empty=skip_empty),
    )
    return (202 if started else 409), {"taskId": task_id, "started": started}


def load_empty(body: dict):
    missing = _need_key()
    if missing:
        return missing
    raw_ids = body.get("orgIds")
    if not isinstance(raw_ids, list) or not raw_ids:
        raise ValueError("Select at least one organization.")
    if len(raw_ids) > MAX_ORGS:
        raise ValueError(f"Select at most {MAX_ORGS} organizations.")
    org_ids = list(dict.fromkeys(_org_id(item) for item in raw_ids))
    task_id, started = jobs.start(
        "Loading empty networks",
        org_ids,
        lambda progress: collectors.load_empty_network_firmware(org_ids, progress),
    )
    return (202 if started else 409), {"taskId": task_id, "started": started}


def progress():
    return 200, jobs.snapshot()


def bundle(query: dict):
    org_id = _org_id((query.get("org") or [""])[0])
    snap = collectors.get_snapshot(org_id)
    if snap is None:
        return 404, {"error": "This organization is not loaded or its cache expired. Load it again."}
    return 200, snap


def uptime(query: dict):
    missing = _need_key()
    if missing:
        return missing
    org_id = _org_id((query.get("org") or [""])[0])
    return 200, collectors.load_uptime(org_id)


def clear_cache(body: dict):
    if jobs.is_running():
        return 409, {"error": "A load is running. Wait for it to finish, then clear the cache."}
    org_id = body.get("orgId")
    removed = cache.clear(_org_id(org_id) if org_id else None)
    log.info("Cache cleared (%s entries)%s", removed, f" for organization {org_id}" if org_id else "")
    return 200, {"ok": True, "removed": removed}


def write_token(body: dict, allow_writes: bool):
    missing = _need_key()
    if missing:
        return missing
    return 200, writes.issue_token(
        allow_writes, body.get("kind"), body.get("orgId"), body.get("networkId"), body.get("product")
    )


def write_cancel(body: dict, allow_writes: bool):
    missing = _need_key()
    if missing:
        return missing
    return 200, writes.cancel(allow_writes, body.get("token"), body.get("confirm"))


def handle_errors(call):
    """Run a route and turn known failures into one-sentence JSON errors."""
    try:
        return call()
    except writes.WriteRefused as exc:
        return exc.status, {"error": str(exc)}
    except meraki.APIError as exc:
        log.warning("Dashboard API error HTTP %s", getattr(exc, "status", "?"))
        return 502, {"error": client.api_error_message(exc)}
    except PermissionError as exc:
        return 401, {"error": str(exc)}
    except ValueError as exc:
        return 400, {"error": str(exc)}
    except collectors.LoadError as exc:
        return 502, {"error": exc.page_message}
    except Exception:
        log.exception("Request failed")
        return 500, {"error": "The request failed. See application.log."}
