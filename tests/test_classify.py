from datetime import datetime, timedelta, timezone

from app import classify
from tests.fakes import ADMINS, FIRMWARE, NETWORKS

NOW = datetime(2026, 11, 20, 12, 0, tzinfo=timezone.utc)
CATALYST_PRODUCTS = FIRMWARE["N_3"]["products"]
SWITCH_PRODUCTS = FIRMWARE["N_1"]["products"]


def test_parse_version_handles_meraki_and_ios_names():
    assert classify.parse_version("MX 26.1.7.2") == (26, 1, 7, 2)
    assert classify.parse_version("IOS XE 17.15.5") == (17, 15, 5)
    assert classify.parse_version("MG 1.10") > classify.parse_version("MG 1.9")
    assert classify.parse_version("Custom version") == ()


def test_release_type_and_latest_stable_use_catalog_dates():
    wireless = FIRMWARE["N_1"]["products"]["wireless"]
    assert classify.release_type_of("MR 33.1.3", wireless) == "beta"
    assert classify.release_type_of("MR 32.2.4", wireless) == "stable"
    assert classify.release_type_of("MR 1.0", wireless) == "unknown"
    assert classify.latest_stable(wireless)["shortName"] == "MR 32.2.5.1"


def test_versions_behind_uses_release_dates_not_parsed_numbers():
    switch = FIRMWARE["N_1"]["products"]["switch"]
    assert classify.versions_behind("MS 18.1.8.1", switch) == 1
    assert classify.versions_behind("MS 18.1.8.2", switch) == 0
    assert classify.versions_behind("MS 9.9.9", switch) is None
    appliance = FIRMWARE["N_2"]["products"]["appliance"]
    assert classify.versions_behind("MX 19.2.8", appliance) == 1


def test_catalyst_from_firmware_catalog_not_model_prefix():
    cloud = {"productType": "switch", "model": "C9300-24P", "firmware": "cs-iosxe-17-15-5", "details": [{"name": "device mode", "value": "managed"}, {"name": "Running software version", "value": "IOS XE 17.15.5"}]}
    monitored = {"productType": "switch", "model": "C9300-48P", "details": [{"name": "device mode", "value": "monitored"}]}
    meraki_ms = {"productType": "switch", "model": "MS130-8P", "details": []}
    lookalike = {"productType": "switch", "model": "C9300-24P", "details": [{"name": "Running software version", "value": "MS 18.1.8.1"}]}
    assert classify.catalyst_mode(cloud, CATALYST_PRODUCTS) == "cloud-managed"
    assert classify.catalyst_mode(monitored, CATALYST_PRODUCTS) == "monitored"
    assert classify.catalyst_mode(meraki_ms, SWITCH_PRODUCTS) == ""
    assert classify.firmware_product(cloud, CATALYST_PRODUCTS) == "switchCatalyst"
    assert classify.firmware_product(cloud, {"switch": SWITCH_PRODUCTS["switch"]}) == "switch"
    assert classify.firmware_product(lookalike, {**SWITCH_PRODUCTS, **CATALYST_PRODUCTS}) == "switch"
    assert classify.firmware_product(meraki_ms, {**SWITCH_PRODUCTS, **CATALYST_PRODUCTS}) == ""
    assert classify.management_mode(monitored) == "monitored"
    assert classify.management_mode(meraki_ms) == ""
    assert classify.catalyst_mode(cloud, SWITCH_PRODUCTS) == ""


def test_monitored_catalyst_is_identified_without_the_catalog():
    # Real shape from a lab org: monitored Catalyst, network carries both catalogs,
    # firmware field is not a catalog id and there is no running-version detail.
    both = {**SWITCH_PRODUCTS, **CATALYST_PRODUCTS}
    for firmware in ("ios-xe-26-01-2", "ios-xe", ""):
        device = {"productType": "switch", "firmware": firmware, "details": [{"name": "device mode", "value": "monitored"}, {"name": "Catalyst serial", "value": "X"}]}
        assert classify.is_device_managed(device)
        assert classify.catalyst_mode(device, both) == "monitored"
    # A non-switch device in monitored mode is not labelled as a Catalyst.
    assert classify.catalyst_mode({"productType": "wireless", "details": [{"name": "device mode", "value": "monitored"}]}, {}) == ""
    # Managed devices keep needing the catalog.
    managed = {"productType": "switch", "firmware": "ios-xe", "details": [{"name": "device mode", "value": "managed"}]}
    assert not classify.is_device_managed(managed)
    assert classify.catalyst_mode(managed, both) == ""


def test_device_managed_is_not_assessed_but_real_findings_still_count():
    level, reasons = classify.severity(compliance_state=classify.DEVICE_MANAGED, cause="", release_type="unknown")
    assert (level, reasons) == ("not-assessed", [])
    # An empty firmware field gives nothing to compare, so it is not assessed rather than OK.
    level, reasons = classify.severity(compliance_state="unknown", cause="unknown", release_type="stable")
    assert (level, reasons) == ("not-assessed", [])
    level, _ = classify.severity(compliance_state="unknown", cause="failed", release_type="stable")
    assert level == "critical"


def test_device_mode_is_exact():
    monitorish = {"details": [{"name": "device mode", "value": "monitoring-only"}]}
    assert classify.management_mode(monitorish) == ""
    assert classify.management_mode({"details": [{"name": "device mode", "value": "managed"}]}) == "managed"


def test_eox_state():
    assert classify.eox_state({"status": "endOfSale", "endOfSupportAt": "2030-01-01T00:00:00Z"}, NOW) == "endOfSale"
    assert classify.eox_state({"status": "endOfSale", "endOfSupportAt": "2024-01-01T00:00:00Z"}, NOW) == "endOfSupport"
    assert classify.eox_state({"status": "", "endOfSupportAt": None}, NOW) == ""
    assert classify.eox_state({"status": "somethingElse", "endOfSaleAt": "2020-01-01T00:00:00Z"}, NOW) == ""


def _cause(**overrides):
    base = dict(
        firmware_field=classify.NOT_CONFIGURED,
        running_short="MR 32.2.4",
        target_short="MR 33.1.3",
        status="online",
        history=[],
        pending=None,
    )
    base.update(overrides)
    return classify.noncompliance_cause(**base)[0]


def test_noncompliance_causes_in_priority_order():
    failed = [{"deviceStatus": "Failed", "upgrade": {"time": "2026-09-01T00:00:00Z", "toVersion": {"shortName": "MR 33.1.3"}}}]
    skipped = [{"deviceStatus": "Skipped", "upgrade": {"time": "2026-09-01T00:00:00Z", "toVersion": {}}}]
    assert _cause(firmware_field="switch-18-1-8") == ""
    assert _cause(firmware_field=classify.FIRMWARE_LOCKED) == "restricted"
    assert _cause(firmware_field="Firmware locked") == ""
    assert _cause(history=failed) == "failed"
    assert _cause(pending={"time": "2026-12-01T00:00:00Z", "toVersion": {"shortName": "MR 33.1.3"}}) == "pending"
    assert _cause(status="dormant") == "offline"
    assert _cause(history=skipped) == "skipped"
    assert _cause(running_short="MX 19.2.8", target_short="MX 26.2.4") == "unknown"
    assert _cause() == "unknown"
    assert _cause(product_key="") == "unknown"
    # The exact locked message wins even when the switch catalog could not be resolved.
    assert _cause(firmware_field=classify.FIRMWARE_LOCKED, product_key="") == "restricted"


def test_noncompliance_cause_tolerates_null_versions():
    null_to = [{"deviceStatus": "Failed", "upgrade": {"time": "2026-09-01T00:00:00Z", "toVersion": None}}]
    assert _cause(history=null_to) == "failed"
    null_time = [{"deviceStatus": "Skipped", "upgrade": {"time": None, "toVersion": {"shortName": "MR 33.1.3"}}}]
    assert _cause(history=null_time) == "skipped"
    assert _cause(pending={"time": "2026-12-01T00:00:00Z", "toVersion": None}) == "pending"


def test_switch_without_a_network_catalog_is_not_guessed():
    meraki_ms = {"productType": "switch", "model": "MS130-8P", "details": []}
    assert classify.firmware_product(meraki_ms, {}) == ""
    assert classify.firmware_product({"productType": "appliance"}, {}) == "appliance"


def test_history_status_exact_values_only():
    assert classify.history_status({"deviceStatus": "Failed"}) == "failed"
    assert classify.history_status({"detailedStatus": "upgrade-failed"}) == "failed"
    assert classify.history_status({"upgrade": {"status": "started"}}) == "in-progress"
    assert classify.history_status({"deviceStatus": "not a failure"}) == "not a failure"
    assert classify.history_status({"deviceStatus": "rescheduled"}) == "rescheduled"


def test_severity_uses_firmware_fields_only():
    level, reasons = classify.severity(compliance_state="compliant", cause="", release_type="stable")
    assert level == "ok" and reasons == []
    level, reasons = classify.severity(compliance_state="compliant", cause="", release_type="beta")
    assert level == "warning" and "Running beta firmware" in reasons
    # The two Dashboard firmware messages are Warning.
    level, reasons = classify.severity(compliance_state="not-configured", cause="unknown", release_type="stable")
    assert level == "warning" and reasons == ["Not running configured version"]
    level, reasons = classify.severity(compliance_state="locked", cause="restricted", release_type="stable")
    assert level == "warning" and reasons == ["Firmware locked"]
    # A failed upgrade is still Critical.
    level, _ = classify.severity(compliance_state="not-configured", cause="failed", release_type="stable")
    assert level == "critical"
    assert classify.firmware_field_state("Firmware locked. extra text") == "compliant"
    assert classify.firmware_field_state(classify.FIRMWARE_LOCKED) == "locked"
    assert classify.firmware_field_state("") == "unknown"


def test_uptime_from_history():
    start = NOW - timedelta(days=31)
    events = [
        {"ts": (NOW - timedelta(days=2)).isoformat(), "device": {"serial": "A"}, "details": {"old": [{"name": "status", "value": "online"}], "new": [{"name": "status", "value": "offline"}]}},
        {"ts": (NOW - timedelta(days=1)).isoformat(), "device": {"serial": "A"}, "details": {"old": [{"name": "status", "value": "offline"}], "new": [{"name": "status", "value": "online"}]}},
    ]
    result = classify.uptime_from_history(events, {"A": "online", "B": "online", "C": "dormant"}, NOW, start)
    assert result["A"]["onlineSince"].startswith((NOW - timedelta(days=1)).date().isoformat())
    assert 96 < result["A"]["availabilityPct"] < 97.5
    assert result["B"]["onlineAllWindow"] is True
    assert result["C"]["availabilityPct"] == 0.0


def test_admin_scope():
    owner, net_admin = ADMINS
    assert classify.admin_network_ids(owner, NETWORKS) is None
    assert classify.admin_network_ids(net_admin, NETWORKS) == ["N_2", "N_3"]
    enterprise = {"orgAccess": "enterprise", "networks": [{"id": "N_1"}]}
    assert classify.admin_network_ids(enterprise, NETWORKS) == ["N_1"]
