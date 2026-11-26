"""Scheduled, staged and recent upgrades, and the admin behind each one from the change log. Pure functions."""

from __future__ import annotations

from datetime import datetime, timedelta

from app.classify import parse_time, version_name

RECENT_DAYS = 90

# Configuration change log entries, matched by exact page and label as Dashboard writes them.
# Scheduling (and cancelling) an upgrade on Organization > Firmware upgrades logs one entry per
# network whose new value is "<firmware id> at <date time zone>", or just "<firmware id>" on cancel.
SCHEDULE_PAGE = "Firmware Upgrades"
SCHEDULE_LABEL = "Scheduled firmware upgrade"
# Moving the date or time on Network-wide > General logs one entry per field under the product's
# firmware label. Only these labels have been seen in the change log; other products show no edits.
RESCHEDULE_PAGE = "General"
RESCHEDULE_LABELS = {
    "appliance": "Security appliance firmware",
    "camera": "Camera firmware",
    "cellularGateway": "Cellular gateway firmware",
}
# A firmware change made through the API is logged with the request path, without product or version.
API_PAGE = "via API"
PRODUCT_NAMES = {
    "appliance": "Security appliance (MX)",
    "switch": "Switch (MS)",
    "switchCatalyst": "Catalyst switch",
    "wireless": "Wireless (MR/CW)",
    "camera": "Camera (MV)",
    "cellularGateway": "Cellular gateway (MG)",
    "sensor": "Sensor (MT)",
    "wirelessController": "Wireless controller",
    "secureConnect": "Secure Connect",
    "campusGateway": "Campus gateway",
    "systemsManager": "Systems Manager",
}


def is_firmware_change(change: dict) -> bool:
    text = f"{change.get('page', '')} {change.get('label', '')}".lower()
    return "firmware" in text


def _admin(change: dict) -> dict:
    return {"name": change.get("adminName") or "", "email": change.get("adminEmail") or "", "ts": change.get("ts") or ""}


def _entries(changes: list[dict], keep, after: datetime | None = None, before: datetime | None = None) -> list[tuple[datetime, dict]]:
    """(time, change) for every change accepted by `keep` with after < time <= before, oldest first."""
    found = []
    for change in changes:
        if not keep(change):
            continue
        when = parse_time(change.get("ts"))
        if when and not (after and when <= after) and not (before and when > before):
            found.append((when, change))
    return sorted(found, key=lambda entry: entry[0])


def scheduled_firmware(change: dict) -> tuple[str, str]:
    """(firmware id, scheduled-for text) of a scheduling entry; ("", "") for anything else, including a cancel."""
    if change.get("page") != SCHEDULE_PAGE or change.get("label") != SCHEDULE_LABEL:
        return "", ""
    firmware, at, when = str(change.get("newValue") or "").partition(" at ")
    return (firmware, when) if at else ("", "")


def who_scheduled(changes: list[dict], network_id: str, product: str, to: dict | None, before: datetime | None = None) -> dict:
    """Who scheduled the upgrade to `to` on this network, and who later moved its date or time.

    Returns {"scheduledBy": ..., "rescheduledBy": ...}; either is None when the change log has no
    matching entry (for example, it is older than the change log window).
    """
    firmware_id = str((to or {}).get("firmware") or "")
    scheduled = _entries(changes, lambda c: firmware_id and c.get("networkId") == network_id and scheduled_firmware(c)[0] == firmware_id, before=before)
    if scheduled:
        scheduled_at, entry = scheduled[-1]
        scheduled_by = {**_admin(entry), "via": "Dashboard", "match": "schedule", "scheduledFor": scheduled_firmware(entry)[1]}
    else:
        api_label = f"PUT /api/v1/networks/{network_id}/firmwareUpgrades"
        api_calls = _entries(changes, lambda c: c.get("page") == API_PAGE and c.get("label") == api_label, before=before)
        scheduled_by = {**_admin(api_calls[-1][1]), "via": "API", "match": "api-call", "scheduledFor": ""} if api_calls else None

    rescheduled_by = None
    label = RESCHEDULE_LABELS.get(product)
    if scheduled and label:
        edits = _entries(
            changes,
            lambda c: c.get("networkId") == network_id and c.get("page") == RESCHEDULE_PAGE and c.get("label") == label and c.get("oldValue") and c.get("newValue"),
            after=scheduled_at,
            before=before,
        )
        if edits:
            rescheduled_by = {
                **_admin(edits[-1][1]),
                "edits": [{**_admin(change), "from": change.get("oldValue"), "to": change.get("newValue")} for _at, change in edits],
            }
    return {"scheduledBy": scheduled_by, "rescheduledBy": rescheduled_by}

def _base_row(kind: str, org: dict, network_id: str, network_name: str, product: str, time, to: dict | None) -> dict:
    """Fields every upgrade row shares; each kind adds its own on top."""
    to = to or {}
    return {
        "kind": kind,
        "orgId": org["id"],
        "orgName": org["name"],
        "networkId": network_id,
        "networkName": network_name,
        "product": product,
        "productName": PRODUCT_NAMES.get(product, product),
        "time": time,
        "toVersion": version_name(to),
        "toReleaseType": to.get("releaseType", ""),
    }


def scheduled_upgrades(org: dict, networks: dict[str, dict], firmware: dict[str, dict], devices_by_net_product: dict, changes: list[dict]) -> list[dict]:
    rows = []
    for network_id, record in firmware.items():
        network = networks.get(network_id) or {}
        for product, info in (record.get("products") or {}).items():
            nxt = info.get("nextUpgrade") or {}
            if not nxt.get("time"):
                continue
            to = nxt.get("toVersion") or {}
            current = info.get("currentVersion") or {}
            targets = devices_by_net_product.get((network_id, product), [])
            rows.append(
                {
                    **_base_row("scheduled", org, network_id, network.get("name", network_id), product, nxt.get("time"), to),
                    "timeZone": network.get("timeZone", ""),
                    "fromVersion": version_name(current),
                    "targetCount": len(targets),
                    "targets": targets,
                    **who_scheduled(changes, network_id, product, to),
                    "cancelable": True,
                }
            )
    rows.sort(key=lambda row: row["time"])
    return rows


def staged_upgrades(org: dict, networks: dict[str, dict], staged: dict[str, list], changes: list[dict]) -> list[dict]:
    rows = []
    for network_id, events in staged.items():
        network = networks.get(network_id) or {}
        for event in events or []:
            products = event.get("products") or {}
            stages = []
            pending = 0
            for stage in event.get("stages") or []:
                milestones = stage.get("milestones") or {}
                status = str(stage.get("status") or "").lower()
                if not status:
                    if milestones.get("canceledAt"):
                        status = "canceled"
                    elif milestones.get("completedAt"):
                        status = "completed"
                    elif milestones.get("startedAt"):
                        status = "in-progress"
                    else:
                        status = "pending"
                if status in ("pending", "scheduled"):
                    pending += 1
                stages.append(
                    {
                        "groupId": (stage.get("group") or {}).get("id", ""),
                        "groupName": (stage.get("group") or {}).get("name", ""),
                        "scheduledFor": milestones.get("scheduledFor", ""),
                        "startedAt": milestones.get("startedAt", ""),
                        "completedAt": milestones.get("completedAt", ""),
                        "status": status,
                    }
                )
            for product, info in products.items():
                to = ((info or {}).get("nextUpgrade") or {}).get("toVersion") or {}
                first = min((stage["scheduledFor"] for stage in stages if stage["scheduledFor"]), default="")
                rows.append(
                    {
                        **_base_row("staged", org, network_id, network.get("name", network_id), product, first, to),
                        "stages": stages,
                        "pendingStages": pending,
                        **who_scheduled(changes, network_id, product, to),
                        "cancelable": pending > 0,
                    }
                )
    rows.sort(key=lambda row: row["time"] or "")
    return rows


def recent_upgrades(org: dict, org_upgrades: list[dict], by_device: list[dict], changes: list[dict], now: datetime, days: int = RECENT_DAYS) -> list[dict]:
    since = now - timedelta(days=days)
    outcomes: dict[str, dict[str, int]] = {}
    for entry in by_device:
        upgrade = entry.get("upgrade") or {}
        batch = upgrade.get("upgradeBatchId")
        if not batch:
            continue
        status = str(entry.get("deviceStatus") or upgrade.get("status") or "unknown").lower()
        counts = outcomes.setdefault(batch, {})
        counts[status] = counts.get(status, 0) + 1

    rows = []
    for item in org_upgrades:
        when = parse_time(item.get("time"))
        status = str(item.get("status") or "")
        if not when or when < since or status.lower() == "scheduled":
            continue
        network = item.get("network") or {}
        product = str(item.get("productTypes") or item.get("productType") or "")
        rows.append(
            {
                **_base_row("recent", org, network.get("id", ""), network.get("name", ""), product, item.get("time", ""), item.get("toVersion")),
                "completedAt": item.get("completedAt") or "",
                "status": status,
                "fromVersion": version_name(item.get("fromVersion")),
                "upgradeBatchId": item.get("upgradeBatchId", ""),
                "deviceOutcomes": outcomes.get(item.get("upgradeBatchId", ""), {}),
                **who_scheduled(changes, network.get("id", ""), product, item.get("toVersion"), before=when),
            }
        )
    rows.sort(key=lambda row: row["time"], reverse=True)
    return rows
