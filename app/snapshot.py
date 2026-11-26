"""Join the raw datasets of one organization into the snapshot the browser filters."""

from __future__ import annotations

from datetime import datetime, timezone

from app import classify, upgrades

DEVICE_MANAGED_DETAIL = (
    "Configuration source is Device: Dashboard does not manage this switch's firmware, "
    "so there is no configured version to compare. The firmware field is shown as received."
)


def _by_serial(items) -> dict:
    return {item.get("serial"): item for item in items or [] if item.get("serial")}


def _history_by_serial(entries) -> dict[str, list[dict]]:
    history: dict[str, list[dict]] = {}
    for entry in entries or []:
        if entry.get("serial"):
            history.setdefault(entry["serial"], []).append(entry)
    return history


def _upgrade_time(item: dict) -> str:
    return (item.get("upgrade") or {}).get("time") or ""


def _device_row(org: dict, device: dict, ctx: dict) -> dict:
    serial = device["serial"]
    network_id = device.get("networkId") or ""
    products = (ctx["firmware"].get(network_id) or {}).get("products") or {}
    device_managed = classify.is_device_managed(device)
    if device_managed:
        # Configuration source: Device. Dashboard sets no firmware target for this
        # switch, so the network catalog says nothing about it. The raw firmware
        # field is kept verbatim in firmwareField and is never mapped to a catalog entry.
        product, info, running = "", None, ""
    else:
        product = classify.firmware_product(device, products)
        info = products.get(product) if product else None
        running = classify.device_detail(device, "Running software version")
        if not running:
            running = classify.short_name_for_firmware_id(device.get("firmware"), info)
    current = (info or {}).get("currentVersion") or {}
    status = ctx["availability"].get(serial, "unknown")
    inv = ctx["inventory"].get(serial) or {}
    eox = inv.get("eox") or {}
    eox_state = classify.eox_state(eox, ctx["now"])
    dev_history = sorted(ctx["history"].get(serial, []), key=_upgrade_time, reverse=True)
    next_upgrade = (info or {}).get("nextUpgrade") or {}
    pending = next_upgrade if next_upgrade.get("time") else None
    release = "" if device_managed else classify.release_type_of(running, info)
    stable = classify.latest_stable(info) or {}
    field_state = classify.firmware_field_state(device.get("firmware"))
    if device_managed:
        state, cause, cause_detail = classify.DEVICE_MANAGED, "", DEVICE_MANAGED_DETAIL
    else:
        state = field_state
        cause, cause_detail = classify.noncompliance_cause(
            firmware_field=device.get("firmware"),
            running_short=running,
            target_short=classify.version_name(current),
            status=status,
            history=dev_history,
            pending=pending,
            product_key=product,
        )
    level, reasons = classify.severity(compliance_state=state, cause=cause, release_type=release)
    latest = dev_history[0] if dev_history else None
    latest_upgrade = (latest or {}).get("upgrade") or {}
    return {
        "orgId": org["id"],
        "orgName": org["name"],
        "serial": serial,
        "name": device.get("name") or serial,
        "model": device.get("model") or "",
        "productType": device.get("productType") or "",
        "firmwareProduct": product,
        "networkId": network_id,
        "networkName": (ctx["networks"].get(network_id) or {}).get("name", network_id or "Not in a network"),
        "tags": list(device.get("tags") or []),
        "mac": device.get("mac") or "",
        "lanIp": device.get("lanIp") or device.get("wan1Ip") or "",
        "url": device.get("url") or "",
        "firmwareField": device.get("firmware") or "",
        # Exact reading of the raw field for every device, whatever its configuration source.
        "firmwareFieldState": field_state,
        "runningVersion": running,
        "targetVersion": classify.version_name(current),
        "releaseType": release,
        "latestStable": classify.version_name(stable),
        "versionsBehind": classify.versions_behind(running, info),
        "managementMode": classify.management_mode(device),
        "catalystMode": classify.catalyst_mode(device, products),
        "status": status,
        "compliance": state,
        "cause": cause,
        "causeDetail": cause_detail,
        "severity": level,
        "reasons": reasons,
        "eoxStatus": eox_state,
        "endOfSaleAt": eox.get("endOfSaleAt") or "",
        "endOfSupportAt": eox.get("endOfSupportAt") or "",
        "sku": inv.get("sku") or "",
        "claimedAt": inv.get("claimedAt") or "",
        "configurationUpdatedAt": device.get("configurationUpdatedAt") or "",
        "pendingUpgrade": {"time": pending.get("time"), "toVersion": classify.version_name(pending.get("toVersion"))}
        if pending
        else None,
        "lastUpgradeStatus": classify.history_status(latest),
        "lastUpgradeTime": latest_upgrade.get("time", ""),
        "lastUpgradeTo": classify.version_name(latest_upgrade.get("toVersion")),
        "history": [
            {
                "time": (item.get("upgrade") or {}).get("time", ""),
                "status": classify.history_status(item),
                "detail": item.get("detailedStatus") or item.get("deviceStatus") or "",
                "from": classify.version_name((item.get("upgrade") or {}).get("fromVersion")),
                "to": classify.version_name((item.get("upgrade") or {}).get("toVersion")),
            }
            for item in dev_history[:5]
        ],
    }


def _network_rows(org: dict, raw: dict, devices: list[dict]) -> tuple[list[dict], list[dict]]:
    """Network rows with their firmware and staged read status, plus the list of failed reads."""
    firmware = raw.get("firmware") or {}
    staged = raw.get("staged") or {}
    fetch_errors = raw.get("fetchErrors") or {}
    firmware_errors = fetch_errors.get("firmware") or {}
    staged_errors = fetch_errors.get("staged") or {}
    skipped_empty = set(raw.get("emptyNetworkIds") or []) if raw.get("skipEmptyNetworks") else set()
    monitored = {row["networkId"] for row in devices if row["managementMode"] == "monitored" and row["networkId"]}

    def firmware_status(net_id: str) -> str:
        if net_id in firmware:
            return "loaded"
        if net_id in firmware_errors:
            return "failed"
        if net_id in skipped_empty:
            return "skipped-empty"
        # Not a read target: the network has no product with firmware (for example Systems Manager only).
        return "no-firmware-products"

    def staged_status(net_id: str) -> str:
        if net_id in staged:
            return "loaded"
        if net_id in staged_errors:
            return "failed"
        # No read attempted: no switch or wireless product, or the network was skipped as empty.
        return ""

    rows, partial = [], []
    for net in raw.get("networks") or []:
        net_id = net.get("id")
        name = net.get("name") or net_id
        row = {
            "orgId": org["id"],
            "orgName": org["name"],
            "id": net_id,
            "name": name,
            "tags": list(net.get("tags") or []),
            "hasMonitored": net_id in monitored,
            "firmwareStatus": firmware_status(net_id),
            "stagedStatus": staged_status(net_id),
        }
        rows.append(row)
        if row["firmwareStatus"] == "failed":
            partial.append({"networkId": net_id, "networkName": name, "dataset": "firmware", "message": firmware_errors[net_id]})
        if row["stagedStatus"] == "failed":
            partial.append({"networkId": net_id, "networkName": name, "dataset": "staged", "message": staged_errors[net_id]})
    return rows, partial


def _release_date(version: dict) -> datetime:
    return classify.parse_time(version.get("releaseDate")) or datetime.min.replace(tzinfo=timezone.utc)


def _firmware_rows(org: dict, networks: dict, firmware: dict, by_net_product: dict) -> list[dict]:
    rows = []
    for net_id, record in firmware.items():
        network = networks.get(net_id) or {}
        for product, info in (record.get("products") or {}).items():
            current = info.get("currentVersion") or {}
            stable = classify.latest_stable(info) or {}
            nxt = info.get("nextUpgrade") or {}
            last = info.get("lastUpgrade") or {}
            rows.append(
                {
                    "orgId": org["id"],
                    "orgName": org["name"],
                    "networkId": net_id,
                    "networkName": network.get("name", net_id),
                    "networkTags": list(network.get("tags") or []),
                    "product": product,
                    "productName": upgrades.PRODUCT_NAMES.get(product, product),
                    "deviceCount": len(by_net_product.get((net_id, product), [])),
                    "currentVersion": classify.version_name(current),
                    "currentReleaseType": current.get("releaseType", ""),
                    "currentReleaseDate": current.get("releaseDate", ""),
                    "latestStable": classify.version_name(stable),
                    "versionsBehind": classify.versions_behind(classify.version_name(current), info),
                    "available": [
                        {
                            "shortName": classify.version_name(version),
                            "releaseType": version.get("releaseType", ""),
                            "releaseDate": version.get("releaseDate", ""),
                        }
                        for version in sorted(info.get("availableVersions") or [], key=_release_date, reverse=True)
                    ],
                    "nextUpgradeTime": nxt.get("time") or "",
                    "nextUpgradeTo": classify.version_name(nxt.get("toVersion")),
                    "lastUpgradeTime": last.get("time") or "",
                    "lastUpgradeFrom": classify.version_name(last.get("fromVersion")),
                    "lastUpgradeTo": classify.version_name(last.get("toVersion")),
                    "participateInNextBetaRelease": bool(info.get("participateInNextBetaRelease")),
                }
            )
    rows.sort(key=lambda row: (row["networkName"].lower(), row["product"]))
    return rows


def _admin_rows(org: dict, raw: dict) -> list[dict]:
    networks_list = raw.get("networks") or []
    return [
        {
            "orgId": org["id"],
            "email": admin.get("email") or "",
            "name": admin.get("name") or "",
            "orgAccess": admin.get("orgAccess") or "none",
            "networkIds": classify.admin_network_ids(admin, networks_list),
        }
        for admin in raw.get("admins") or []
    ]


def build(org: dict, raw: dict, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    networks = {net["id"]: net for net in raw.get("networks") or [] if net.get("id")}
    firmware = raw.get("firmware") or {}
    ctx = {
        "now": now,
        "networks": networks,
        "firmware": firmware,
        "availability": {
            serial: str(item.get("status") or "unknown") for serial, item in _by_serial(raw.get("availabilities")).items()
        },
        "inventory": _by_serial(raw.get("inventory")),
        "history": _history_by_serial(raw.get("byDevice")),
    }
    changes = [change for change in raw.get("changes") or [] if upgrades.is_firmware_change(change)]

    devices = []
    by_net_product: dict[tuple[str, str], list[dict]] = {}
    for device in raw.get("devices") or []:
        if not device.get("serial"):
            continue
        row = _device_row(org, device, ctx)
        devices.append(row)
        by_net_product.setdefault((row["networkId"], row["firmwareProduct"]), []).append(
            {"serial": row["serial"], "name": row["name"], "model": row["model"], "status": row["status"]}
        )
    network_rows, partial = _network_rows(org, raw, devices)

    return {
        "org": {"id": org["id"], "name": org["name"]},
        "fetchedAt": now.isoformat(),
        "networks": network_rows,
        "devices": devices,
        "firmware": _firmware_rows(org, networks, firmware, by_net_product),
        "upgrades": {
            "scheduled": upgrades.scheduled_upgrades(org, networks, firmware, by_net_product, changes),
            "staged": upgrades.staged_upgrades(org, networks, raw.get("staged") or {}, changes),
            "recent": upgrades.recent_upgrades(org, raw.get("orgUpgrades") or [], raw.get("byDevice") or [], changes, now),
        },
        "admins": _admin_rows(org, raw),
        "unavailable": sorted(raw.get("unavailable") or []),
        "partial": partial,
        "firmwareDeferredForEmpty": bool(raw.get("skipEmptyNetworks")) and bool(raw.get("emptyNetworkIds")),
    }
