"""Read-only collection, one call at a time. Every dataset goes through the 10-minute cache."""

from __future__ import annotations

import logging
import time
from datetime import datetime, timedelta, timezone

import meraki

from app import classify, client, snapshot
from app.cache import cache

log = logging.getLogger("fwcc")

CHANGE_LOG_DAYS = 180
UPTIME_WINDOW_SECONDS = 31 * 24 * 3600 - 300
STAGED_PRODUCTS = {"switch", "wireless"}
NO_FIRMWARE_PRODUCTS = {"systemsManager"}
# Dashboard answers 400/404 for a network with nothing staged; any other error means the read failed.
STAGED_NONE_STATUSES = {400, 404}


class LoadError(RuntimeError):
    def __init__(self, page_message: str):
        super().__init__(page_message)
        self.page_message = page_message


def list_organizations() -> list[dict]:
    def fetch():
        rows = client.dashboard().organizations.getOrganizations(total_pages="all")
        return [
            {
                "id": str(org.get("id")),
                "name": org.get("name") or str(org.get("id")),
                "apiEnabled": bool((org.get("api") or {}).get("enabled", True)),
                "region": ((org.get("cloud") or {}).get("region") or {}).get("name", ""),
            }
            for org in rows
            if org.get("id")
        ]

    orgs, _ = cache.get_or_fetch("_all", "organizations", fetch)
    return sorted(orgs, key=lambda org: org["name"].lower())


def _org_datasets(dash, org_id: str):
    org = dash.organizations
    since = (datetime.now(timezone.utc) - timedelta(days=CHANGE_LOG_DAYS)).isoformat()
    return {
        "networks": ("networks", True, lambda: org.getOrganizationNetworks(org_id, total_pages="all")),
        "devices": ("devices", True, lambda: org.getOrganizationDevices(org_id, total_pages="all", perPage=1000)),
        "availabilities": (
            "device status",
            False,
            lambda: org.getOrganizationDevicesAvailabilities(org_id, total_pages="all", perPage=1000),
        ),
        "inventory": (
            "inventory and EoX",
            False,
            lambda: org.getOrganizationInventoryDevices(org_id, total_pages="all", perPage=1000, usedState="used"),
        ),
        "orgUpgrades": (
            "upgrade history",
            False,
            lambda: org.getOrganizationFirmwareUpgrades(org_id, total_pages="all", perPage=1000),
        ),
        "byDevice": (
            "per-device upgrade status",
            False,
            lambda: org.getOrganizationFirmwareUpgradesByDevice(org_id, total_pages="all", perPage=1000),
        ),
        "admins": ("admins", False, lambda: org.getOrganizationAdmins(org_id)),
        "changes": (
            "firmware change log",
            False,
            lambda: [
                change
                for change in org.getOrganizationConfigurationChanges(org_id, t0=since, total_pages="all", perPage=5000)
                if "firmware" in f"{change.get('page', '')} {change.get('label', '')}".lower()
            ],
        ),
    }


def _describe(name: str, value) -> str:
    if isinstance(value, list):
        return f"{len(value)} records"
    if isinstance(value, dict):
        return f"{len(value)} fields"
    return "loaded"


def _mark_unavailable(org: dict, raw: dict, label: str, message: str) -> None:
    log.warning("%s · %s unavailable: %s", org["name"], label, message)
    unavailable = raw.setdefault("unavailable", [])
    if label not in unavailable:
        unavailable.append(label)


def _fetch_named(org: dict, raw: dict, specs: dict, names: tuple[str, ...], progress) -> None:
    org_id = org["id"]
    progress.add_total(len(names))
    for name in names:
        label, required, fetch = specs[name]
        progress.step(f"{org['name']}: reading {label}")
        try:
            value, hit = cache.get_or_fetch(org_id, name, fetch)
        except meraki.APIError as exc:
            message = client.api_error_message(exc)
            if required:
                raise LoadError(f"{org['name']}: could not read {label}. {message}") from exc
            _mark_unavailable(org, raw, label, message)
            value, hit = None, False
        except LoadError as exc:
            _mark_unavailable(org, raw, label, exc.page_message)
            value, hit = None, False
        raw[name] = value
        outcome = "cached" if hit else _describe(name, value) if value is not None else "n/a"
        progress.advance(f"{org['name']}: {label} · {outcome}")
        log.info("%s · %s · %s", org["name"], label, outcome)


def _store_snapshot(org: dict, raw: dict) -> dict:
    snap = snapshot.build(org, raw)
    cache.put(org["id"], "raw", raw)
    cache.put(org["id"], "snapshot", snap)
    return snap


def load_org(org: dict, progress, index: int, org_count: int, skip_empty: bool = False) -> tuple[dict, bool]:
    """Return (snapshot, from_cache) for one organization."""
    org_id = org["id"]
    cached, _ = cache.get(org_id, "snapshot")
    if cached is not None:
        progress.add_total(1)
        progress.advance(f"{org['name']}: from cache")
        log.info("[org %s/%s] %s · from cache (%s devices)", index, org_count, org["name"], len(cached["devices"]))
        return cached, True

    dash = client.dashboard()
    specs = _org_datasets(dash, org_id)
    raw: dict = {"unavailable": []}
    _fetch_named(org, raw, specs, tuple(specs), progress)
    _fetch_network_firmware(org, dash, raw, progress, skip_empty=skip_empty)
    snap = _store_snapshot(org, raw)
    return snap, False


def _occupied_network_ids(raw: dict) -> set[str]:
    return {device.get("networkId") for device in raw.get("devices") or [] if device.get("networkId")}


def _fetch_network_firmware(org: dict, dash, raw: dict, progress, *, skip_empty: bool, only_empty: bool = False) -> None:
    org_id = org["id"]
    occupied = _occupied_network_ids(raw)
    networks = raw.get("networks") or []

    def wanted(net: dict) -> bool:
        net_id = net.get("id")
        if not net_id:
            return False
        empty = net_id not in occupied
        if only_empty:
            return empty
        if skip_empty:
            return not empty
        return True

    have_fw = raw.get("firmware") or {}
    have_staged = raw.get("staged") or {}
    firmware_targets = [
        net
        for net in networks
        if wanted(net)
        and net["id"] not in have_fw
        and set(net.get("productTypes") or []) - NO_FIRMWARE_PRODUCTS
    ]
    staged_targets = [
        net
        for net in networks
        if wanted(net) and net["id"] not in have_staged and STAGED_PRODUCTS & set(net.get("productTypes") or [])
    ]
    skipped = [net["id"] for net in networks if net.get("id") and net["id"] not in occupied]
    raw["emptyNetworkIds"] = skipped
    if only_empty:
        raw["skipEmptyNetworks"] = False
    else:
        raw["skipEmptyNetworks"] = bool(skip_empty)
    if skip_empty and skipped and not only_empty:
        log.info("%s · skipping firmware for %s empty network(s)", org["name"], len(skipped))
        progress.step(f"{org['name']}: skipped {len(skipped)} empty network(s)")
    progress.add_total(len(firmware_targets) + len(staged_targets))

    # Per-network read failures are kept so the page can say which networks are missing data,
    # instead of showing them as having nothing scheduled.
    errors = raw.setdefault("fetchErrors", {})
    firmware_errors: dict[str, str] = errors.setdefault("firmware", {})
    staged_errors: dict[str, str] = errors.setdefault("staged", {})

    firmware: dict[str, dict] = dict(raw.get("firmware") or {})
    total_nets = len(firmware_targets)
    for number, net in enumerate(firmware_targets, start=1):
        line = f"Network {number}/{total_nets}: {net.get('name')}"
        progress.step(f"{org['name']} · {line}")
        firmware_errors.pop(net["id"], None)
        try:
            record, _hit = cache.get_or_fetch(
                org_id, f"fw:{net['id']}", lambda net_id=net["id"]: dash.networks.getNetworkFirmwareUpgrades(net_id)
            )
            firmware[net["id"]] = record
            products = record.get("products") or {}
            nxt = [p for p, info in products.items() if (info.get("nextUpgrade") or {}).get("time")]
            outcome = f"{len(products)} products" + (f" · scheduled: {', '.join(nxt)}" if nxt else "")
        except meraki.APIError as exc:
            message = client.api_error_message(exc)
            firmware_errors[net["id"]] = message
            outcome = f"firmware n/a ({message})"
            log.warning("[%s/%s] %s · %s", number, total_nets, net.get("name"), outcome)
        progress.advance(f"{org['name']} · {line} · {outcome}")
        log.info("[%s/%s] %s · %s", number, total_nets, net.get("name"), outcome)
    raw["firmware"] = firmware

    staged: dict[str, list] = dict(raw.get("staged") or {})
    for number, net in enumerate(staged_targets, start=1):
        progress.step(f"{org['name']} · staged upgrades {number}/{len(staged_targets)}: {net.get('name')}")
        staged_errors.pop(net["id"], None)
        try:
            events, _hit = cache.get_or_fetch(
                org_id,
                f"staged:{net['id']}",
                lambda net_id=net["id"]: dash.networks.getNetworkFirmwareUpgradesStagedEvents(net_id),
            )
            if isinstance(events, dict):
                events = [events] if events.get("stages") or events.get("products") else []
            staged[net["id"]] = events or []
            outcome = f"{len(staged[net['id']])} staged events"
        except meraki.APIError as exc:
            if exc.status in STAGED_NONE_STATUSES:
                staged[net["id"]] = []
                outcome = "no staged events"
            else:
                # Not stored as an empty list: "could not read" must not look like "nothing staged".
                message = client.api_error_message(exc)
                staged_errors[net["id"]] = message
                outcome = f"staged events n/a ({message})"
                log.warning("[%s/%s] %s · %s", number, len(staged_targets), net.get("name"), outcome)
        progress.advance(f"{org['name']} · staged {number}/{len(staged_targets)} · {outcome}")
        log.debug("staged %s · %s", net.get("name"), outcome)
    raw["staged"] = staged


def load_orgs(org_ids: list[str], force: bool, progress, skip_empty: bool = False) -> str:
    started = time.time()
    progress.step("Reading organizations")
    known = {org["id"]: org for org in list_organizations()}
    targets = [known[org_id] for org_id in org_ids if org_id in known]
    if not targets:
        raise LoadError("None of the selected organizations is visible to this API key.")
    if force:
        for org in targets:
            cache.clear(org["id"])
    log.info("Loading %s organization(s): %s", len(targets), ", ".join(org["name"] for org in targets))
    total_devices = 0
    cached_orgs = 0
    for index, org in enumerate(targets, start=1):
        snap, from_cache = load_org(org, progress, index, len(targets), skip_empty=skip_empty)
        total_devices += len(snap["devices"])
        cached_orgs += int(from_cache)
        log.info(
            "[org %s/%s] %s · %s networks · %s devices · %s scheduled upgrades",
            index,
            len(targets),
            org["name"],
            len(snap["networks"]),
            len(snap["devices"]),
            len(snap["upgrades"]["scheduled"]),
        )
    elapsed = time.time() - started
    names = targets[0]["name"] if len(targets) == 1 else f"{len(targets)} organizations"
    summary = f"{names}: {total_devices} devices in {elapsed:.0f}s"
    if cached_orgs:
        summary += f" ({cached_orgs} from cache)"
    log.info("Load finished · %s", summary)
    return summary


def load_empty_network_firmware(org_ids: list[str], progress) -> str:
    """Fetch firmware for networks that have no devices and were skipped on the first load."""
    started = time.time()
    known = {org["id"]: org for org in list_organizations()}
    count = 0
    for org_id in org_ids:
        raw, _ = cache.get(org_id, "raw")
        snap, _ = cache.get(org_id, "snapshot")
        if raw is None or snap is None:
            raise LoadError("Load the organization first, then load empty networks.")
        org = known.get(org_id) or snap["org"]
        dash = client.dashboard()
        before = len(raw.get("firmware") or {})
        _fetch_network_firmware(org, dash, raw, progress, skip_empty=False, only_empty=True)
        _store_snapshot(org, raw)
        count += max(0, len(raw.get("firmware") or {}) - before)
        log.info("%s · empty-network firmware loaded", org.get("name"))
    elapsed = time.time() - started
    return f"Firmware for empty networks: {count} network(s) in {elapsed:.0f}s"


def get_snapshot(org_id: str) -> dict | None:
    snap, _ = cache.get(org_id, "snapshot")
    return snap


def load_uptime(org_id: str) -> dict:
    """Online-since and availability per device over the last 31 days, cached with the org."""

    def fetch():
        dash = client.dashboard()
        log.info("Reading availability history for organization %s", org_id)
        events = dash.organizations.getOrganizationDevicesAvailabilitiesChangeHistory(
            org_id, timespan=UPTIME_WINDOW_SECONDS, total_pages="all", perPage=1000
        )
        statuses, _ = cache.get_or_fetch(
            org_id,
            "availabilities",
            lambda: dash.organizations.getOrganizationDevicesAvailabilities(org_id, total_pages="all", perPage=1000),
        )
        now = datetime.now(timezone.utc)
        current = {item["serial"]: str(item.get("status") or "") for item in statuses if item.get("serial")}
        result = classify.uptime_from_history(events, current, now, now - timedelta(seconds=UPTIME_WINDOW_SECONDS))
        log.info("Availability history · %s events · %s devices", len(events), len(result))
        return {"windowDays": 31, "devices": result, "fetchedAt": now.isoformat()}

    value, _ = cache.get_or_fetch(org_id, "uptime", fetch)
    return value
