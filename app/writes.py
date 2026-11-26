"""The only module that changes Dashboard state: canceling firmware upgrades.

A cancel needs all of these:
- the server was started with --allow-writes,
- a one-time token issued for that exact upgrade (5 minutes, single use),
- the network name typed exactly,
- a fresh read just before the write showing the upgrade is still pending.
"""

from __future__ import annotations

import re
import secrets
import threading
import time

import meraki

from app import audit, client
from app.cache import cache

TOKEN_SECONDS = 300
_NETWORK_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_ORG_ID = re.compile(r"^[0-9]{1,20}$")
_PRODUCT = re.compile(r"^[A-Za-z]{2,40}$")
KINDS = ("scheduled", "staged")
STALE_DATASETS = ("snapshot", "raw", "byDevice", "orgUpgrades")

_lock = threading.Lock()
_tokens: dict[str, dict] = {}


class WriteRefused(Exception):
    """A gate refused the write. The message is safe to show on the page."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def _require_enabled(allow_writes: bool) -> None:
    if not allow_writes:
        raise WriteRefused("Writes are disabled. Restart the server with --allow-writes to cancel upgrades.", 403)


def _validate(kind, org_id, network_id, product) -> None:
    if kind not in KINDS:
        raise WriteRefused("Unknown cancel type.")
    if not _ORG_ID.fullmatch(str(org_id or "")):
        raise WriteRefused("Organization id is not valid.")
    if not _NETWORK_ID.fullmatch(str(network_id or "")):
        raise WriteRefused("Network id is not valid.")
    if not _PRODUCT.fullmatch(str(product or "")):
        raise WriteRefused("Product is not valid.")


def _pending_scheduled(dash, network_id: str, product: str) -> dict:
    record = dash.networks.getNetworkFirmwareUpgrades(network_id)
    info = (record.get("products") or {}).get(product) or {}
    nxt = info.get("nextUpgrade") or {}
    if not nxt.get("time"):
        raise WriteRefused("This upgrade is no longer scheduled. Reload to see the current state.", 409)
    current = info.get("currentVersion") or {}
    if not current.get("id"):
        raise WriteRefused("The network has no current version to keep, so the upgrade cannot be canceled here.", 409)
    return {"info": info, "next": nxt, "current": current}


def _staged_events(dash, network_id: str) -> list[dict]:
    events = dash.networks.getNetworkFirmwareUpgradesStagedEvents(network_id)
    if isinstance(events, dict):
        events = [events]
    return [event for event in events or [] if isinstance(event, dict)]


def _stage_state(stage: dict) -> str:
    status = str(stage.get("status") or "").lower()
    if status:
        return status
    milestones = stage.get("milestones") or {}
    if milestones.get("canceledAt"):
        return "canceled"
    if milestones.get("completedAt"):
        return "completed"
    if milestones.get("startedAt"):
        return "in-progress"
    return "pending"


def _pending_staged(dash, network_id: str, product: str) -> dict:
    for event in _staged_events(dash, network_id):
        if product not in (event.get("products") or {}):
            continue
        stages = event.get("stages") or []
        pending = [stage for stage in stages if _stage_state(stage) in ("pending", "scheduled")]
        if pending:
            started = [stage for stage in stages if _stage_state(stage) in ("completed", "in-progress", "started")]
            to = ((event["products"][product] or {}).get("nextUpgrade") or {}).get("toVersion") or {}
            return {"event": event, "pending": pending, "started": started, "to": to}
    raise WriteRefused("No pending staged stages remain for this product. Reload to see the current state.", 409)


def issue_token(allow_writes: bool, kind, org_id, network_id, product) -> dict:
    _require_enabled(allow_writes)
    _validate(kind, org_id, network_id, product)
    dash = client.dashboard()
    network = dash.networks.getNetwork(network_id)
    if str(network.get("organizationId", org_id)) != str(org_id):
        raise WriteRefused("The network does not belong to that organization.")
    name = network.get("name") or network_id
    if kind == "scheduled":
        state = _pending_scheduled(dash, network_id, product)
        to = state["next"].get("toVersion") or {}
        summary = (
            f"Cancel the {product} upgrade on {name} to {to.get('shortName', 'the new version')} "
            f"scheduled for {state['next'].get('time')}. Devices stay on {state['current'].get('shortName', 'the current version')}."
        )
    else:
        state = _pending_staged(dash, network_id, product)
        summary = (
            f"Cancel {len(state['pending'])} pending stage(s) of the staged {product} upgrade on {name} "
            f"to {state['to'].get('shortName', 'the new version')}. Stages already started or completed are kept."
        )
    token = secrets.token_urlsafe(24)
    with _lock:
        now = time.time()
        for stale in [key for key, item in _tokens.items() if item["expires"] < now]:
            del _tokens[stale]
        _tokens[token] = {
            "kind": kind,
            "orgId": str(org_id),
            "networkId": network_id,
            "networkName": name,
            "product": product,
            "expires": now + TOKEN_SECONDS,
        }
    audit.record("cancel-requested", kind=kind, org=org_id, network=network_id, product=product)
    return {"token": token, "networkName": name, "summary": summary, "expiresIn": TOKEN_SECONDS}


def cancel(allow_writes: bool, token, confirm) -> dict:
    _require_enabled(allow_writes)
    with _lock:
        request = _tokens.pop(str(token or ""), None)
    if request is None or request["expires"] < time.time():
        raise WriteRefused("This confirmation has expired or was already used. Start the cancel again.", 403)
    if str(confirm or "").strip() != request["networkName"]:
        audit.record("cancel-refused", reason="name-mismatch", network=request["networkId"], product=request["product"])
        raise WriteRefused("The typed name does not match the network name. Nothing was changed.", 403)

    dash = client.dashboard()
    network_id, product, kind = request["networkId"], request["product"], request["kind"]
    try:
        if kind == "scheduled":
            state = _pending_scheduled(dash, network_id, product)
            to = (state["next"].get("toVersion") or {}).get("shortName", "")
            dash.networks.updateNetworkFirmwareUpgrades(
                network_id,
                products={product: {"nextUpgrade": {"toVersion": {"id": state["current"]["id"]}}}},
            )
            after = (dash.networks.getNetworkFirmwareUpgrades(network_id).get("products") or {}).get(product) or {}
            verified = not (after.get("nextUpgrade") or {}).get("time")
        else:
            state = _pending_staged(dash, network_id, product)
            to = state["to"].get("shortName", "")
            stages = [
                {
                    "group": {"id": (stage.get("group") or {}).get("id")},
                    "milestones": {"scheduledFor": (stage.get("milestones") or {}).get("scheduledFor")},
                }
                for stage in state["started"]
            ]
            dash.networks.rollbacksNetworkFirmwareUpgradesStagedEvents(
                network_id,
                stages=stages,
                reasons=[{"category": "other", "comment": "Pending stages canceled from Firmware Control Center"}],
            )
            try:
                _pending_staged(dash, network_id, product)
                verified = False
            except WriteRefused:
                verified = True
    except meraki.APIError as exc:
        message = client.api_error_message(exc)
        audit.record("cancel-failed", kind=kind, org=request["orgId"], network=network_id, product=product, status=getattr(exc, "status", ""))
        raise WriteRefused(message, 403 if getattr(exc, "status", None) in (401, 403) else 502) from exc

    cache.clear(request["orgId"], list(STALE_DATASETS) + [f"fw:{network_id}", f"staged:{network_id}"])
    audit.record(
        "cancel-done",
        kind=kind,
        org=request["orgId"],
        network=network_id,
        name=request["networkName"],
        product=product,
        to=to,
        verified=verified,
    )
    message = (
        f"Canceled the {product} upgrade on {request['networkName']}."
        if verified
        else f"The cancel request was sent for {request['networkName']}, but the upgrade still shows as pending. Check Dashboard."
    )
    return {"ok": True, "verified": verified, "message": message, "orgId": request["orgId"]}
