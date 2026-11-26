import pytest

from app import client, keyholder
from app.cache import cache
from tests.fakes import FakeDashboard

TEST_KEY = "ab" * 20


@pytest.fixture(autouse=True)
def clean_state(monkeypatch):
    monkeypatch.delenv(keyholder.ENV_NAME, raising=False)
    keyholder.clear_pasted_key()
    cache.clear()
    client.reset()
    yield
    keyholder.clear_pasted_key()
    cache.clear()
    client.reset()


@pytest.fixture
def fake(monkeypatch):
    dashboard = FakeDashboard()
    monkeypatch.setenv(keyholder.ENV_NAME, TEST_KEY)
    monkeypatch.setattr(client, "dashboard", lambda: dashboard)
    return dashboard
