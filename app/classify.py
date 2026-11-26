"""Pure classification rules. No SDK calls here, so every rule is testable with plain data.

Every label comes from an exact Dashboard field or from a closed list of values
that endpoint documents. Partial, prefix and suffix matches are not used to
decide a model, a firmware version or an operation mode. When the payload is
ambiguous, the result is unknown and the page shows why.
"""

from __future__ import annotations

from datetime import datetime, timezone

# Exact firmware field values returned on organization devices.
NOT_CONFIGURED = "Not running configured version"
FIRMWARE_LOCKED = "Firmware locked. Please contact support."

# releaseType on firmware version objects.
RELEASE_TYPES = frozenset({"stable", "candidate", "beta", "legacy"})

# getOrganizationInventoryDevices eoxStatuses.
EOX_STATUSES = frozenset({"endOfSale", "endOfSupport", "nearEndOfSupport"})

# getOrganizationFirmwareUpgradesByDevice upgradeStatuses, plus deviceStatus
# and detailedStatus values observed as whole strings on that endpoint.
DEVICE_STATUS = {
    "failed": "failed",
    "completed": "completed",
    "skipped": "skipped",
    "canceled": "canceled",
    "cancelled": "canceled",
}
DETAILED_STATUS = {
    "upgrade-failed": "failed",
}
UPGRADE_STATUS = {
    "canceled": "canceled",
    "completed": "completed",
    "scheduled": "scheduled",
    "started": "in-progress",
}

SWITCH_FIRMWARE_KEYS = ("switch", "switchCatalyst")
DEVICE_MODES = frozenset({"managed", "monitored"})
ORG_WIDE_ACCESS = frozenset({"full", "read-only"})


def _fold(value) -> str:
    return str(value or "").strip().casefold()


def _exact_name(item_name: str, wanted: str) -> bool:
    return str(item_name or "").strip().casefold() == wanted.strip().casefold()


def version_name(version: dict | None) -> str:
    """shortName of a Dashboard version object, or '' when the object or the field is missing or null."""
    if not isinstance(version, dict):
        return ""
    return str(version.get("shortName") or "")


def parse_version(short_name: str | None) -> tuple[int, ...]:
    """Numeric parts of a Dashboard shortName. Not used to classify health."""
    parts = []
    token = ""
    for char in str(short_name or ""):
        if char.isdigit():
            token += char
        elif token:
            parts.append(int(token))
            token = ""
    if token:
        parts.append(int(token))
    return tuple(parts)


def parse_time(value) -> datetime | None:
    if not value:
        return None
    text = str(value).strip().replace(" UTC", "Z").replace(" ", "T", 1)
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def device_detail(device: dict, name: str) -> str:
    for item in device.get("details") or []:
        if _exact_name(item.get("name", ""), name):
            return str(item.get("value") or "")
    return ""


def management_mode(device: dict) -> str:
    """Exact 'device mode' detail: managed, monitored, or '' if Dashboard omitted it."""
    mode = _fold(device_detail(device, "device mode"))
    return mode if mode in DEVICE_MODES else ""


def version_in_product(device: dict, product_info: dict | None) -> bool:
    """True when the device's running shortName or firmware id is listed on this product."""
    if not product_info:
        return False
    running = device_detail(device, "Running software version")
    firmware_id = device.get("firmware")
    for version in known_versions(product_info):
        if running and version.get("shortName") == running:
            return True
        if firmware_id and version.get("firmware") == firmware_id:
            return True
    return False


def firmware_product(device: dict, network_products: dict | None = None) -> str:
    """Firmware product key for this device.

    Switch vs Catalyst is taken from the network's firmware product keys, or
    from an exact version match when both keys exist. Model strings are not used.
    """
    product = str(device.get("productType") or "")
    products = network_products or {}
    if product != "switch":
        return product
    present = [key for key in SWITCH_FIRMWARE_KEYS if key in products]
    if len(present) == 1:
        return present[0]
    if len(present) == 0:
        # No switch catalog for this network (for example, its firmware could not be read):
        # MS and Catalyst cannot be told apart.
        return ""
    hits = [key for key in present if version_in_product(device, products.get(key))]
    if len(hits) == 1:
        return hits[0]
    return ""


def is_catalyst_switch(device: dict, network_products: dict | None = None) -> bool:
    return firmware_product(device, network_products) == "switchCatalyst"


def is_device_managed(device: dict) -> bool:
    """True when the exact 'device mode' detail says monitored (Configuration source: Device).

    Dashboard does not manage firmware for these devices, so no network catalog
    target applies to them.
    """
    return management_mode(device) == "monitored"


def catalyst_mode(device: dict, network_products: dict | None = None) -> str:
    """Catalyst operating mode from the exact 'device mode' detail.

    'monitored' needs no catalog: the detail alone says Dashboard only monitors
    the switch. 'cloud-managed' still needs the network catalog to place the
    device on switchCatalyst, because that is the only way to tell it from an MS.
    Returns 'monitored', 'cloud-managed', or '' (an MS, or a Catalyst whose mode is not reported).
    """
    mode = management_mode(device)
    if mode == "monitored" and device.get("productType") == "switch":
        return "monitored"
    if firmware_product(device, network_products) != "switchCatalyst":
        return ""
    if mode == "managed":
        return "cloud-managed"
    return ""


def known_versions(product_info: dict | None) -> list[dict]:
    """Every version object the network firmware record mentions, without duplicates."""
    if not product_info:
        return []
    found = []
    candidates = [product_info.get("currentVersion")]
    candidates += list(product_info.get("availableVersions") or [])
    last = product_info.get("lastUpgrade") or {}
    candidates += [last.get("fromVersion"), last.get("toVersion")]
    candidates.append((product_info.get("nextUpgrade") or {}).get("toVersion"))
    seen = set()
    for version in candidates:
        if not isinstance(version, dict) or not version.get("shortName"):
            continue
        key = (version.get("id"), version.get("shortName"))
        if key in seen:
            continue
        seen.add(key)
        found.append(version)
    return found


def find_version(short_name: str | None, product_info: dict | None) -> dict | None:
    if not short_name:
        return None
    for version in known_versions(product_info):
        if version.get("shortName") == short_name:
            return version
    return None


def short_name_for_firmware_id(firmware_field: str | None, product_info: dict | None) -> str:
    if not firmware_field:
        return ""
    for version in known_versions(product_info):
        if version.get("firmware") == firmware_field:
            return version_name(version)
    return ""


def release_type_of(short_name: str | None, product_info: dict | None) -> str:
    version = find_version(short_name, product_info)
    if not version:
        return "unknown"
    kind = str(version.get("releaseType") or "").strip()
    folded = _fold(kind)
    return folded if folded in RELEASE_TYPES else (kind or "unknown")


def latest_stable(product_info: dict | None) -> dict | None:
    """Stable version with the newest releaseDate on this network. None if dates tie or are missing."""
    dated = []
    for version in known_versions(product_info):
        if _fold(version.get("releaseType")) != "stable":
            continue
        when = parse_time(version.get("releaseDate"))
        if when:
            dated.append((when, version))
    if not dated:
        return None
    newest = max(when for when, _ in dated)
    winners = [version for when, version in dated if when == newest]
    if len(winners) != 1:
        return None
    return winners[0]


def versions_behind(running_short: str | None, product_info: dict | None) -> int | None:
    """Count of stable availableVersions with a later releaseDate than the running version.

    Returns None when the running shortName is not in the catalog or has no date.
    """
    running = find_version(running_short, product_info)
    if not running:
        return None
    run_date = parse_time(running.get("releaseDate"))
    if not run_date or not product_info:
        return None
    newer = {
        version.get("id") or version.get("shortName")
        for version in (product_info.get("availableVersions") or [])
        if _fold(version.get("releaseType")) == "stable"
        and version.get("shortName") != running_short
        and (when := parse_time(version.get("releaseDate")))
        and when > run_date
    }
    return len(newer)


def eox_state(eox: dict | None, now: datetime) -> str:
    """EoX status from inventory. Dates only confirm that end of support has already passed."""
    if not eox:
        return ""
    support = parse_time(eox.get("endOfSupportAt"))
    if support and support <= now:
        return "endOfSupport"
    status = str(eox.get("status") or "")
    return status if status in EOX_STATUSES else ""


DEVICE_MANAGED = "device-managed"


def firmware_field_state(firmware_field: str | None) -> str:
    """Exact reading of the device's raw firmware field.

    'locked' and 'not-configured' are the two whole Dashboard messages, 'unknown' is an empty
    field, and anything else is a version identifier ('compliant').
    """
    text = str(firmware_field or "").strip()
    if not text:
        return "unknown"
    if _fold(text) == _fold(FIRMWARE_LOCKED):
        return "locked"
    if _fold(text) == _fold(NOT_CONFIGURED):
        return "not-configured"
    return "compliant"


def _latest_history(history: list[dict]) -> dict | None:
    if not history:
        return None
    return max(
        history,
        key=lambda item: parse_time((item.get("upgrade") or {}).get("time"))
        or datetime.min.replace(tzinfo=timezone.utc),
    )


def _mapped_status(raw, table: dict[str, str]) -> str:
    return table.get(_fold(raw), "")


def history_status(entry: dict | None) -> str:
    if not entry:
        return ""
    mapped = (
        _mapped_status(entry.get("deviceStatus"), DEVICE_STATUS)
        or _mapped_status(entry.get("detailedStatus"), DETAILED_STATUS)
        or _mapped_status((entry.get("upgrade") or {}).get("status"), UPGRADE_STATUS)
    )
    if mapped:
        return mapped
    return str(entry.get("deviceStatus") or (entry.get("upgrade") or {}).get("status") or "")


def noncompliance_cause(
    *,
    firmware_field: str | None,
    running_short: str | None,
    target_short: str | None,
    status: str,
    history: list[dict],
    pending: dict | None,
    product_key: str = "set",
) -> tuple[str, str]:
    """Why a device is not on its configured version, using only Dashboard fields.

    Returns (cause, detail). Causes: restricted, failed, pending, offline,
    skipped, canceled, unknown, or '' when the device is compliant.
    """
    state = firmware_field_state(firmware_field)
    if state == "compliant":
        return "", ""
    # The exact locked message is a cause on its own, whatever the catalog says.
    if state == "locked":
        return "restricted", "Dashboard firmware field: Firmware locked. Please contact support."
    if not product_key:
        return (
            "unknown",
            "This switch could not be placed on the network's switch or Catalyst firmware catalog "
            "(both exist and the running version is not unique to one, or the catalog could not be read), "
            "so the configured version is unknown.",
        )
    if state == "unknown":
        return "unknown", "Dashboard did not return a firmware field for this device."
    latest = _latest_history(history)
    latest_status = history_status(latest)
    latest_to = version_name(((latest or {}).get("upgrade") or {}).get("toVersion"))
    when = str(((latest or {}).get("upgrade") or {}).get("time") or "")
    if latest_status == "failed":
        return "failed", f"The last upgrade to {latest_to or 'the target'} failed ({when[:16]})."
    if pending and pending.get("time"):
        to = version_name(pending.get("toVersion")) or "a new version"
        return "pending", f"An upgrade to {to} is scheduled for {str(pending['time'])[:16]}."
    if status in ("offline", "dormant"):
        return "offline", f"The device is {status}. It cannot take the configured version until it checks in."
    if latest_status == "skipped":
        return "skipped", f"The device skipped the last upgrade to {latest_to or 'the target'} ({when[:16]})."
    if latest_status == "canceled":
        return "canceled", f"The last upgrade to {latest_to or 'the target'} was canceled ({when[:16]})."
    running = running_short or "(not reported)"
    target = target_short or "(not reported)"
    return (
        "unknown",
        f"Dashboard reports this device is not on the configured version ({target}). "
        f"It is running {running}. No failed, skipped, canceled or pending upgrade explains the mismatch.",
    )


def severity(
    *,
    compliance_state: str,
    cause: str,
    release_type: str,
) -> tuple[str, list[str]]:
    """Return ('ok' | 'warning' | 'critical' | 'not-assessed', reasons) from firmware fields only.

    Lifecycle (end of sale, end of support) is deliberately not an input: it is shown in its
    own Lifecycle filter and tiles. Version distance is not a health input either.
    """
    critical, warning = [], []
    if cause == "failed":
        critical.append("Upgrade failed")
    if compliance_state == "locked":
        warning.append("Firmware locked")
    if compliance_state == "not-configured" and cause != "failed":
        warning.append("Not running configured version")
    if _fold(release_type) in ("beta", "candidate"):
        warning.append(f"Running {_fold(release_type)} firmware")
    if critical:
        return "critical", critical + warning
    if warning:
        return "warning", warning
    if compliance_state in (DEVICE_MANAGED, "unknown"):
        # Nothing wrong was found, but nothing was checked either: a device-managed switch has
        # no configured version, and an empty firmware field gives nothing to compare.
        return "not-assessed", []
    return "ok", []


def uptime_from_history(
    events: list[dict],
    current_status: dict[str, str],
    now: datetime,
    window_start: datetime,
) -> dict[str, dict]:
    """Reduce availability change history to online-since and availability percent per serial."""
    by_serial: dict[str, list[tuple[datetime, str, str]]] = {}
    for event in events:
        serial = (event.get("device") or {}).get("serial")
        when = parse_time(event.get("ts"))
        if not serial or not when:
            continue
        details = event.get("details") or {}
        old = _status_value(details.get("old"))
        new = _status_value(details.get("new"))
        by_serial.setdefault(serial, []).append((when, old, new))

    window = max((now - window_start).total_seconds(), 1.0)
    result = {}
    for serial, status in current_status.items():
        changes = sorted(by_serial.get(serial, []))
        if not changes:
            online = status == "online"
            result[serial] = {
                "onlineSince": "",
                "onlineAllWindow": online,
                "availabilityPct": 100.0 if online else (0.0 if status in ("offline", "dormant") else None),
                "changes": 0,
            }
            continue
        state = changes[0][1] or "unknown"
        cursor = window_start
        online_seconds = 0.0
        last_online_start = None
        for when, _old, new in changes:
            if state == "online":
                online_seconds += (when - cursor).total_seconds()
            if new == "online" and state != "online":
                last_online_start = when
            state = new or state
            cursor = when
        if state == "online":
            online_seconds += (now - cursor).total_seconds()
        result[serial] = {
            "onlineSince": last_online_start.isoformat() if (state == "online" and last_online_start) else "",
            "onlineAllWindow": False,
            "availabilityPct": round(100.0 * max(0.0, min(online_seconds, window)) / window, 2),
            "changes": len(changes),
        }
    return result


def _status_value(entries) -> str:
    for item in entries or []:
        if _exact_name(item.get("name", ""), "status"):
            return str(item.get("value") or "")
    return ""


def admin_network_ids(admin: dict, networks: list[dict]) -> list[str] | None:
    """Networks an admin can see. None means every network in the organization."""
    if str(admin.get("orgAccess") or "") in ORG_WIDE_ACCESS:
        return None
    allowed = {item.get("id") for item in admin.get("networks") or [] if item.get("id")}
    admin_tags = {item.get("tag") for item in admin.get("tags") or [] if item.get("tag")}
    if admin_tags:
        for network in networks:
            if admin_tags & set(network.get("tags") or []):
                allowed.add(network["id"])
    return sorted(allowed)
