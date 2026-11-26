from app import collectors
from app.jobs import Progress
from tests.fakes import ORG, api_error


def _fail_for(method, failing: dict[str, int]):
    def call(network_id):
        if network_id in failing:
            raise api_error(failing[network_id])
        return method(network_id)

    return call


def _load(fake):
    snap, _ = collectors.load_org(dict(ORG), Progress("test"), 1, 1)
    return snap


def test_failed_network_reads_are_reported_not_hidden(fake):
    networks = fake.networks
    networks.getNetworkFirmwareUpgrades = _fail_for(networks.getNetworkFirmwareUpgrades, {"N_3": 500})
    networks.getNetworkFirmwareUpgradesStagedEvents = _fail_for(networks.getNetworkFirmwareUpgradesStagedEvents, {"N_1": 429})
    snap = _load(fake)
    nets = {net["id"]: net for net in snap["networks"]}
    assert nets["N_3"]["firmwareStatus"] == "failed"
    assert nets["N_1"]["firmwareStatus"] == "loaded"
    assert nets["N_1"]["stagedStatus"] == "failed"
    assert {(item["networkId"], item["dataset"]) for item in snap["partial"]} == {("N_3", "firmware"), ("N_1", "staged")}
    # A failed staged read is not turned into "nothing staged".
    assert snap["upgrades"]["staged"] == []
    # Switches in the network whose catalog failed are not guessed as MS or Catalyst.
    for device in snap["devices"]:
        if device["networkId"] == "N_3" and device["managementMode"] != "monitored":
            assert device["firmwareProduct"] == "" and device["targetVersion"] == ""


def test_nothing_staged_answer_is_not_a_failure(fake):
    snap = _load(fake)
    assert snap["partial"] == []
    nets = {net["id"]: net for net in snap["networks"]}
    assert all(net["stagedStatus"] != "failed" for net in nets.values())
    assert all(net["firmwareStatus"] == "loaded" for net in nets.values())
