from datetime import datetime, timezone

from app import snapshot, upgrades
from tests.fakes import CHANGES, ORG, raw_datasets

NOW = datetime(2026, 11, 20, 12, 0, tzinfo=timezone.utc)


def _snap():
    return snapshot.build(ORG, raw_datasets(), NOW)


def _device(snap, serial):
    return next(d for d in snap["devices"] if d["serial"] == serial)


def test_device_rows_join_status_firmware_and_eox():
    snap = _snap()
    assert len(snap["devices"]) == 6
    ap = _device(snap, "AAAA-0003")
    assert ap["runningVersion"] == "MR 32.2.4"
    assert ap["targetVersion"] == "MR 33.1.3"
    assert ap["cause"] == "failed"
    assert ap["severity"] == "critical"
    assert ap["eoxStatus"] == "endOfSale"
    branch = _device(snap, "AAAA-0004")
    assert branch["status"] == "dormant"
    assert branch["cause"] == "offline"
    assert branch["eoxStatus"] == "endOfSupport"
    switch = _device(snap, "AAAA-0002")
    assert switch["versionsBehind"] == 1 and switch["severity"] == "ok"


def test_catalyst_devices_and_monitored_networks():
    snap = _snap()
    cloud = _device(snap, "AAAA-0005")
    monitored = _device(snap, "AAAA-0006")
    assert cloud["catalystMode"] == "cloud-managed" and cloud["firmwareProduct"] == "switchCatalyst"
    assert monitored["catalystMode"] == "monitored" and monitored["compliance"] == "device-managed"
    # No catalog target, no running version, no severity verdict: only the raw field, verbatim.
    assert monitored["firmwareProduct"] == "" and monitored["runningVersion"] == "" and monitored["targetVersion"] == ""
    assert monitored["firmwareField"] == "ios-xe-26-01-2"
    assert monitored["cause"] == "" and monitored["severity"] == "not-assessed"
    # The raw firmware field is read exactly, for every device, whatever its configuration source.
    assert monitored["firmwareFieldState"] == "compliant"
    assert _device(snap, "AAAA-0003")["firmwareFieldState"] == "not-configured"
    assert _device(snap, "AAAA-0002")["firmwareFieldState"] == "compliant"
    nets = {net["id"]: net for net in snap["networks"]}
    assert nets["N_3"]["hasMonitored"] is True
    assert nets["N_1"]["hasMonitored"] is False


def test_empty_firmware_field_is_not_assessed():
    raw = raw_datasets()
    device = next(d for d in raw["devices"] if d["serial"] == "AAAA-0002")
    device["firmware"] = ""
    row = _device(snapshot.build(ORG, raw, NOW), "AAAA-0002")
    assert row["firmwareFieldState"] == "unknown" and row["severity"] == "not-assessed"


def test_scheduled_staged_and_recent_upgrades():
    snap = _snap()
    scheduled = snap["upgrades"]["scheduled"]
    assert len(scheduled) == 1
    row = scheduled[0]
    assert row["product"] == "appliance" and row["toVersion"] == "MX 26.2.5"
    assert row["targetCount"] == 1
    assert row["scheduledBy"]["email"] == "owner@example.com" and row["scheduledBy"]["match"] == "schedule"
    assert row["scheduledBy"]["scheduledFor"] == "2026-11-24 02:00:00 CET"
    # Only the date edit after the schedule entry, on this product's label, with real values.
    assert row["rescheduledBy"]["email"] == "netadmin@example.com"
    assert [(e["from"], e["to"]) for e in row["rescheduledBy"]["edits"]] == [("2026-11-24", "2026-11-30")]
    staged = snap["upgrades"]["staged"]
    assert len(staged) == 1 and staged[0]["pendingStages"] == 1 and staged[0]["cancelable"]
    recent = snap["upgrades"]["recent"]
    assert [r["upgradeBatchId"] for r in recent] == ["B1"]
    assert recent[0]["deviceOutcomes"] == {"failed": 1}
    assert recent[0]["scheduledBy"]["match"] == "api-call" and recent[0]["rescheduledBy"] is None


def test_who_scheduled_matches_the_exact_firmware_id_only():
    target = {"firmware": "mx-26.2.5"}
    assert upgrades.scheduled_firmware(CHANGES[1]) == ("", "")  # a cancel has no " at <time>"
    # Another firmware id has no scheduling entry; only the product-less API call is left.
    other = upgrades.who_scheduled(CHANGES, "N_1", "appliance", {"firmware": "mx-26.2.6"})
    assert other["scheduledBy"]["match"] == "api-call" and other["rescheduledBy"] is None
    # A product with no known General-page label gets no edits, even with a schedule entry.
    assert upgrades.who_scheduled(CHANGES, "N_1", "wireless", target)["rescheduledBy"] is None
    before = datetime(2026, 8, 1, tzinfo=timezone.utc)
    assert upgrades.who_scheduled(CHANGES, "N_1", "appliance", target, before=before) == {"scheduledBy": None, "rescheduledBy": None}
    assert upgrades.who_scheduled(CHANGES, "N_9", "appliance", target) == {"scheduledBy": None, "rescheduledBy": None}
    assert upgrades.who_scheduled(CHANGES, "N_1", "appliance", {})["scheduledBy"]["match"] == "api-call"


def test_admin_scope_in_snapshot():
    snap = _snap()
    admins = {a["email"]: a for a in snap["admins"]}
    assert admins["owner@example.com"]["networkIds"] is None
    assert admins["netadmin@example.com"]["networkIds"] == ["N_2", "N_3"]


def test_firmware_rows_list_available_versions_newest_first():
    snap = _snap()
    wireless = next(r for r in snap["firmware"] if r["product"] == "wireless")
    assert wireless["latestStable"] == "MR 32.2.5.1"
    assert wireless["available"][0]["shortName"] == "MR 33.1.3"
