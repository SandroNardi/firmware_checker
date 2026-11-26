import logging
import re
from pathlib import Path

import pytest

from app import writes
from tests.fakes import FakeDashboard


def test_writes_are_refused_without_the_flag(fake):
    with pytest.raises(writes.WriteRefused) as info:
        writes.issue_token(False, "scheduled", "100", "N_1", "appliance")
    assert info.value.status == 403
    assert fake.writes == []


def test_scheduled_cancel_needs_token_and_exact_name(fake, caplog):
    grant = writes.issue_token(True, "scheduled", "100", "N_1", "appliance")
    assert grant["networkName"] == "Home Lab"
    with pytest.raises(writes.WriteRefused):
        writes.cancel(True, grant["token"], "home lab")
    assert fake.writes == []
    with pytest.raises(writes.WriteRefused):
        writes.cancel(True, grant["token"], "Home Lab")

    grant = writes.issue_token(True, "scheduled", "100", "N_1", "appliance")
    with caplog.at_level(logging.WARNING, logger="fwcc.audit"):
        result = writes.cancel(True, grant["token"], "Home Lab")
    assert result["verified"] is True
    kind, network, body = fake.writes[0]
    assert (kind, network) == ("update", "N_1")
    assert body["products"]["appliance"]["nextUpgrade"]["toVersion"]["id"] == "26546"
    assert "AUDIT cancel-done" in caplog.text


def test_cancel_refused_when_upgrade_no_longer_pending(fake):
    grant = writes.issue_token(True, "scheduled", "100", "N_1", "appliance")
    fake.networks.firmware["N_1"]["products"]["appliance"]["nextUpgrade"] = {"time": "", "toVersion": {}}
    with pytest.raises(writes.WriteRefused) as info:
        writes.cancel(True, grant["token"], "Home Lab")
    assert info.value.status == 409
    assert fake.writes == []


def test_no_token_for_unscheduled_product(fake):
    with pytest.raises(writes.WriteRefused):
        writes.issue_token(True, "scheduled", "100", "N_1", "switch")


def test_staged_cancel_keeps_started_stages(fake):
    grant = writes.issue_token(True, "staged", "100", "N_1", "switch")
    result = writes.cancel(True, grant["token"], "Home Lab")
    assert result["verified"] is True
    kind, _network, body = fake.writes[0]
    assert kind == "rollback"
    assert [stage["group"]["id"] for stage in body["stages"]] == ["G1"]


def test_read_only_key_gets_a_clear_message(monkeypatch):
    from app import client

    dashboard = FakeDashboard(write_status=403)
    monkeypatch.setenv("MERAKI_API", "a" * 40)
    monkeypatch.setattr(client, "dashboard", lambda: dashboard)
    grant = writes.issue_token(True, "scheduled", "100", "N_1", "appliance")
    with pytest.raises(writes.WriteRefused) as info:
        writes.cancel(True, grant["token"], "Home Lab")
    assert info.value.status == 403
    assert "read-only" in str(info.value)


def test_invalid_ids_are_refused(fake):
    with pytest.raises(writes.WriteRefused):
        writes.issue_token(True, "scheduled", "100", "../etc", "appliance")
    with pytest.raises(writes.WriteRefused):
        writes.issue_token(True, "delete", "100", "N_1", "appliance")


def test_no_other_module_calls_sdk_write_methods():
    write_call = re.compile(r"\.(update|create|delete|rollbacks|defer|cancel|claim|remove|provision|reboot)[A-Z]\w*\(")
    root = Path(__file__).resolve().parents[1]
    offenders = []
    for path in [root / "server.py", *sorted((root / "app").glob("*.py"))]:
        if path.name == "writes.py":
            continue
        if write_call.search(path.read_text(encoding="utf-8")):
            offenders.append(path.name)
    assert offenders == []
