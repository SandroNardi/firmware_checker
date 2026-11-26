"""A fake Meraki SDK shaped like real Dashboard responses. Serials and ids are invented."""

from __future__ import annotations

import copy

import meraki

ORG = {"id": "100", "name": "Lab Org"}

NETWORKS = [
    {"id": "N_1", "organizationId": "100", "name": "Home Lab", "productTypes": ["appliance", "switch", "wireless"], "tags": ["stable", "emea"], "timeZone": "Europe/Rome", "isBoundToConfigTemplate": False},
    {"id": "N_2", "organizationId": "100", "name": "Branch", "productTypes": ["appliance"], "tags": ["branch"], "timeZone": "Europe/Rome", "isBoundToConfigTemplate": False},
    {"id": "N_3", "organizationId": "100", "name": "Campus", "productTypes": ["switch"], "tags": ["campus"], "timeZone": "Europe/Rome", "isBoundToConfigTemplate": False},
]


def _details(running, mode="managed"):
    return [{"name": "Running software version", "value": running}, {"name": "device mode", "value": mode}]


DEVICES = [
    {"serial": "AAAA-0001", "name": "MX Home", "model": "MX75", "productType": "appliance", "networkId": "N_1", "tags": [], "mac": "aa:00:00:00:00:01", "firmware": "wired-26-2-4", "details": _details("MX 26.2.4")},
    {"serial": "AAAA-0002", "name": "SW Core", "model": "MS130-8P", "productType": "switch", "networkId": "N_1", "tags": ["core"], "mac": "aa:00:00:00:00:02", "firmware": "switch-18-1-8", "details": _details("MS 18.1.8.1")},
    {"serial": "AAAA-0003", "name": "AP 1", "model": "MR44", "productType": "wireless", "networkId": "N_1", "tags": ["ap"], "mac": "aa:00:00:00:00:03", "firmware": "Not running configured version", "details": _details("MR 32.2.4")},
    {"serial": "AAAA-0004", "name": "Branch MX", "model": "MX67", "productType": "appliance", "networkId": "N_2", "tags": [], "mac": "aa:00:00:00:00:04", "firmware": "Not running configured version", "details": _details("MX 19.2.8")},
    {"serial": "AAAA-0005", "name": "C9300 cloud", "model": "C9300-24P", "productType": "switch", "networkId": "N_3", "tags": [], "mac": "aa:00:00:00:00:05", "firmware": "cs-iosxe-17-15-5", "details": _details("IOS XE 17.15.5")},
    {"serial": "AAAA-0006", "name": "C9300 monitored", "model": "C9300-48P", "productType": "switch", "networkId": "N_3", "tags": [], "mac": "aa:00:00:00:00:06", "firmware": "ios-xe-26-01-2", "details": [{"name": "device mode", "value": "monitored"}, {"name": "Catalyst serial", "value": "FOC0000A0AA"}]},
]

AVAILABILITIES = [
    {"serial": "AAAA-0001", "status": "online"},
    {"serial": "AAAA-0002", "status": "online"},
    {"serial": "AAAA-0003", "status": "online"},
    {"serial": "AAAA-0004", "status": "dormant"},
    {"serial": "AAAA-0005", "status": "online"},
    {"serial": "AAAA-0006", "status": "alerting"},
]

INVENTORY = [
    {"serial": "AAAA-0002", "model": "MS130-8P", "sku": "MS130-8P-HW", "eox": {"status": "", "endOfSaleAt": None, "endOfSupportAt": None}},
    {"serial": "AAAA-0003", "model": "MR44", "sku": "MR44-HW", "eox": {"status": "endOfSale", "endOfSaleAt": "2025-03-28T00:00:00Z", "endOfSupportAt": "2030-03-28T00:00:00Z"}},
    {"serial": "AAAA-0004", "model": "MX67", "sku": "MX67-HW", "eox": {"status": "endOfSupport", "endOfSaleAt": "2020-01-01T00:00:00Z", "endOfSupportAt": "2024-01-01T00:00:00Z"}},
]


def _v(vid, short, kind, date):
    return {"id": vid, "firmware": short.lower().replace(" ", "-"), "releaseType": kind, "releaseDate": date, "shortName": short}


FIRMWARE = {
    "N_1": {
        "products": {
            "appliance": {
                "currentVersion": _v("26546", "MX 26.2.4", "stable", "2026-11-01T00:00:00Z"),
                "lastUpgrade": {"time": "2026-11-05T09:47:32Z", "fromVersion": _v("24165", "MX 26.2.3", "stable", "2026-10-01T00:00:00Z"), "toVersion": _v("26546", "MX 26.2.4", "stable", "2026-11-01T00:00:00Z")},
                "nextUpgrade": {"time": "2026-11-30T02:00:00Z", "toVersion": _v("28593", "MX 26.2.5", "candidate", "2026-11-15T00:00:00Z")},
                "availableVersions": [_v("15806", "MX 19.2.8", "stable", "2023-01-01T00:00:00Z"), _v("26546", "MX 26.2.4", "stable", "2026-11-01T00:00:00Z"), _v("28593", "MX 26.2.5", "candidate", "2026-11-15T00:00:00Z")],
            },
            "switch": {
                "currentVersion": _v("23129", "MS 18.1.8.1", "stable", "2026-06-01T00:00:00Z"),
                "nextUpgrade": {"time": "", "toVersion": {}},
                "availableVersions": [_v("23129", "MS 18.1.8.1", "stable", "2026-06-01T00:00:00Z"), _v("26758", "MS 18.1.8.2", "stable", "2026-09-01T00:00:00Z"), _v("25492", "MS 18.1.9", "candidate", "2026-10-01T00:00:00Z")],
            },
            "wireless": {
                "currentVersion": _v("23047", "MR 33.1.3", "beta", "2026-09-01T00:00:00Z"),
                "nextUpgrade": {"time": "", "toVersion": {}},
                "availableVersions": [_v("21265", "MR 32.2.4", "stable", "2026-05-01T00:00:00Z"), _v("23047", "MR 33.1.3", "beta", "2026-09-01T00:00:00Z"), _v("28594", "MR 32.2.5.1", "stable", "2026-08-01T00:00:00Z")],
            },
        },
        "upgradeWindow": {"dayOfWeek": "Mon", "hourOfDay": "2:00"},
    },
    "N_2": {
        "products": {
            "appliance": {
                "currentVersion": _v("26546", "MX 26.2.4", "stable", "2026-11-01T00:00:00Z"),
                "nextUpgrade": {"time": "", "toVersion": {}},
                "availableVersions": [_v("15806", "MX 19.2.8", "stable", "2023-01-01T00:00:00Z"), _v("26546", "MX 26.2.4", "stable", "2026-11-01T00:00:00Z")],
            }
        }
    },
    "N_3": {
        "products": {
            "switchCatalyst": {
                "currentVersion": _v("11977", "IOS XE 17.15.5", "stable", "2025-06-01T00:00:00Z"),
                "nextUpgrade": {"time": "", "toVersion": {}},
                "availableVersions": [_v("11977", "IOS XE 17.15.5", "stable", "2025-06-01T00:00:00Z"), _v("24041", "IOS XE 17.18.4.1", "stable", "2026-01-01T00:00:00Z"), _v("26372", "IOS XE 26.2.1", "beta", "2026-10-01T00:00:00Z")],
            }
        }
    },
}

BY_DEVICE = [
    {"serial": "AAAA-0003", "deviceStatus": "Failed", "detailedStatus": "upgrade-failed", "upgrade": {"time": "2026-09-02T15:00:00Z", "upgradeBatchId": "B1", "status": "Completed", "fromVersion": {"shortName": "MR 32.2.4"}, "toVersion": {"shortName": "MR 33.1.3"}}},
    {"serial": "AAAA-0002", "deviceStatus": "Completed", "detailedStatus": None, "upgrade": {"time": "2026-09-02T07:15:30Z", "upgradeBatchId": "B2", "status": "Completed", "fromVersion": {"shortName": "MS 18.1.7.1"}, "toVersion": {"shortName": "MS 18.1.8.1"}}},
]

ORG_UPGRADES = [
    {"upgradeId": "U1", "upgradeBatchId": "B1", "network": {"id": "N_1", "name": "Home Lab"}, "status": "Completed", "time": "2026-09-02T15:00:00Z", "completedAt": "2026-09-02 15:30:00 UTC", "productTypes": "wireless", "toVersion": _v("23047", "MR 33.1.3", "beta", "2026-09-01T00:00:00Z"), "fromVersion": _v("21265", "MR 32.2.4", "stable", "2026-05-01T00:00:00Z")},
    {"upgradeId": "U0", "upgradeBatchId": "B0", "network": {"id": "N_1", "name": "Home Lab"}, "status": "Completed", "time": "2020-10-22T07:37:47Z", "productTypes": "camera", "toVersion": _v("1", "MV 4.8", "legacy", "2020-01-01T00:00:00Z"), "fromVersion": _v("2", "MV 4.5", "legacy", "2019-01-01T00:00:00Z")},
]

ADMINS = [
    {"id": "1", "name": "Owner", "email": "owner@example.com", "orgAccess": "full", "networks": [], "tags": []},
    {"id": "2", "name": "Net admin", "email": "netadmin@example.com", "orgAccess": "none", "networks": [{"id": "N_2", "access": "full"}], "tags": [{"tag": "campus", "access": "read-only"}]},
]

CHANGES = [
    # Shapes copied from a real change log: schedule, cancel, General-page date edit and its empty "save" entry.
    {"ts": "2026-11-18T09:00:00Z", "adminName": "Net admin", "adminEmail": "netadmin@example.com", "networkId": "N_1", "page": "General", "label": "Security appliance firmware", "oldValue": "2026-11-20", "newValue": "2026-11-21"},
    {"ts": "2026-11-18T09:30:00Z", "adminName": "Owner", "adminEmail": "owner@example.com", "networkId": "N_1", "page": "Firmware Upgrades", "label": "Scheduled firmware upgrade", "oldValue": "mx-26.2.5 at 2026-11-21 02:00:00 CET", "newValue": "mx-26.2.4"},
    {"ts": "2026-11-19T09:00:00Z", "adminName": "Owner", "adminEmail": "owner@example.com", "networkId": "N_1", "page": "Firmware Upgrades", "label": "Scheduled firmware upgrade", "oldValue": "mx-26.2.4", "newValue": "mx-26.2.5 at 2026-11-24 02:00:00 CET"},
    {"ts": "2026-11-19T10:32:40Z", "adminName": "Net admin", "adminEmail": "netadmin@example.com", "networkId": "N_1", "page": "General", "label": "Security appliance firmware", "oldValue": "2026-11-24", "newValue": "2026-11-30"},
    {"ts": "2026-11-19T10:32:41Z", "adminName": "Net admin", "adminEmail": "netadmin@example.com", "networkId": "N_1", "page": "General", "label": "Security appliance firmware", "oldValue": "", "newValue": ""},
    {"ts": "2026-11-19T10:35:00Z", "adminName": "Net admin", "adminEmail": "netadmin@example.com", "networkId": "N_1", "page": "General", "label": "Camera firmware", "oldValue": "11:32", "newValue": "11:40"},
    {"ts": "2026-08-30T10:00:00Z", "adminName": "Owner", "adminEmail": "owner@example.com", "networkId": "N_1", "page": "via API", "label": "PUT /api/v1/networks/N_1/firmwareUpgrades", "oldValue": "", "newValue": ""},
    {"ts": "2026-11-19T10:00:00Z", "adminName": "Owner", "adminEmail": "owner@example.com", "networkId": "N_1", "page": "Addressing", "label": "VLAN 10", "oldValue": "", "newValue": ""},
]

STAGED = {
    "N_1": {
        "products": {"switch": {"nextUpgrade": {"toVersion": {"id": "26758", "shortName": "MS 18.1.8.2", "releaseDate": "2026-09-01T00:00:00Z"}}}},
        "stages": [
            {"group": {"id": "G1", "name": "Canary"}, "milestones": {"scheduledFor": "2026-11-20T02:00:00Z", "startedAt": "2026-11-20T02:00:00Z", "completedAt": "2026-11-20T02:30:00Z"}},
            {"group": {"id": "G2", "name": "Rest"}, "milestones": {"scheduledFor": "2026-11-27T02:00:00Z"}},
        ],
    }
}


def api_error(status):
    class _Response:
        reason = "error"
        status_code = status
        text = "{}"

        def json(self):
            return {"errors": ["fake error"]}

    return meraki.APIError({"tags": ["x"], "operation": "fake"}, _Response())


class _Organizations:
    def __init__(self, parent):
        self.p = parent

    def _log(self, name):
        self.p.calls.append(name)

    def getOrganizations(self, **kwargs):
        self._log("getOrganizations")
        return [{"id": ORG["id"], "name": ORG["name"], "api": {"enabled": True}}]

    def getOrganizationNetworks(self, org_id, **kwargs):
        self._log("getOrganizationNetworks")
        return copy.deepcopy(NETWORKS)

    def getOrganizationDevices(self, org_id, **kwargs):
        self._log("getOrganizationDevices")
        return copy.deepcopy(DEVICES)

    def getOrganizationDevicesAvailabilities(self, org_id, **kwargs):
        self._log("getOrganizationDevicesAvailabilities")
        return copy.deepcopy(AVAILABILITIES)

    def getOrganizationInventoryDevices(self, org_id, **kwargs):
        self._log("getOrganizationInventoryDevices")
        return copy.deepcopy(INVENTORY)

    def getOrganizationFirmwareUpgrades(self, org_id, **kwargs):
        self._log("getOrganizationFirmwareUpgrades")
        return copy.deepcopy(ORG_UPGRADES)

    def getOrganizationFirmwareUpgradesByDevice(self, org_id, **kwargs):
        self._log("getOrganizationFirmwareUpgradesByDevice")
        return copy.deepcopy(BY_DEVICE)

    def getOrganizationAdmins(self, org_id, **kwargs):
        self._log("getOrganizationAdmins")
        return copy.deepcopy(ADMINS)

    def getOrganizationConfigurationChanges(self, org_id, **kwargs):
        self._log("getOrganizationConfigurationChanges")
        return copy.deepcopy(CHANGES)

    def getOrganizationDevicesAvailabilitiesChangeHistory(self, org_id, **kwargs):
        self._log("getOrganizationDevicesAvailabilitiesChangeHistory")
        return [
            {"ts": "2026-11-19T08:00:00Z", "device": {"serial": "AAAA-0001"}, "details": {"old": [{"name": "status", "value": "offline"}], "new": [{"name": "status", "value": "online"}]}},
        ]


class _Networks:
    def __init__(self, parent):
        self.p = parent
        self.firmware = copy.deepcopy(FIRMWARE)
        self.staged = copy.deepcopy(STAGED)

    def getNetwork(self, network_id):
        self.p.calls.append("getNetwork")
        return next(dict(net) for net in NETWORKS if net["id"] == network_id)

    def getNetworkFirmwareUpgrades(self, network_id):
        self.p.calls.append("getNetworkFirmwareUpgrades")
        return copy.deepcopy(self.firmware[network_id])

    def getNetworkFirmwareUpgradesStagedEvents(self, network_id):
        self.p.calls.append("getNetworkFirmwareUpgradesStagedEvents")
        if network_id not in self.staged:
            raise api_error(400)
        return copy.deepcopy(self.staged[network_id])

    def updateNetworkFirmwareUpgrades(self, network_id, **kwargs):
        self.p.calls.append("updateNetworkFirmwareUpgrades")
        self.p.writes.append(("update", network_id, kwargs))
        if self.p.write_status:
            raise api_error(self.p.write_status)
        for product, body in (kwargs.get("products") or {}).items():
            info = self.firmware[network_id]["products"][product]
            if body["nextUpgrade"]["toVersion"]["id"] == info["currentVersion"]["id"]:
                info["nextUpgrade"] = {"time": "", "toVersion": {}}
        return {}

    def rollbacksNetworkFirmwareUpgradesStagedEvents(self, network_id, stages, **kwargs):
        self.p.calls.append("rollbacksNetworkFirmwareUpgradesStagedEvents")
        self.p.writes.append(("rollback", network_id, {"stages": stages, **kwargs}))
        event = self.staged[network_id]
        for stage in event["stages"]:
            if not (stage.get("milestones") or {}).get("startedAt"):
                stage["milestones"]["canceledAt"] = "2026-11-21T00:00:00Z"
        return {}


class FakeDashboard:
    def __init__(self, write_status=None):
        self.calls: list[str] = []
        self.writes: list[tuple] = []
        self.write_status = write_status
        self.organizations = _Organizations(self)
        self.networks = _Networks(self)


def raw_datasets():
    return {
        "networks": copy.deepcopy(NETWORKS),
        "devices": copy.deepcopy(DEVICES),
        "availabilities": copy.deepcopy(AVAILABILITIES),
        "inventory": copy.deepcopy(INVENTORY),
        "firmware": copy.deepcopy(FIRMWARE),
        "byDevice": copy.deepcopy(BY_DEVICE),
        "orgUpgrades": copy.deepcopy(ORG_UPGRADES),
        "admins": copy.deepcopy(ADMINS),
        "changes": copy.deepcopy(CHANGES),
        "staged": {"N_1": [copy.deepcopy(STAGED["N_1"])], "N_3": []},
    }
