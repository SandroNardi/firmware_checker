import logging
import threading

import pytest

from app import api, jobs, keyholder
from app.cache import TTLCache
from tests.conftest import TEST_KEY


def test_environment_key_is_used_and_paste_wins(monkeypatch):
    assert not keyholder.has_key()
    monkeypatch.setenv(keyholder.ENV_NAME, TEST_KEY)
    assert keyholder.key_source() == "env"
    assert keyholder.get_key() == TEST_KEY
    other = "f" * 40
    keyholder.set_pasted_key(other)
    assert keyholder.key_source() == "paste"
    assert keyholder.get_key() == other
    keyholder.clear_pasted_key()
    assert keyholder.get_key() == TEST_KEY


def test_bad_pasted_key_is_refused():
    with pytest.raises(ValueError):
        keyholder.set_pasted_key("not-a-key")


def test_key_never_reaches_logs_or_status(monkeypatch, caplog):
    monkeypatch.setenv(keyholder.ENV_NAME, TEST_KEY)
    logger = logging.getLogger("fwcc.test")
    handler = logging.StreamHandler()
    handler.addFilter(keyholder.RedactFilter())
    caplog.handler.addFilter(keyholder.RedactFilter())
    with caplog.at_level(logging.INFO, logger="fwcc.test"):
        logger.info("calling with key %s", TEST_KEY)
    assert TEST_KEY not in caplog.text
    assert "[redacted]" in caplog.text
    _status, payload = api.status(False)
    assert TEST_KEY not in str(payload)
    assert payload["keySource"] == "env"


def test_cache_expires_after_ttl_and_clears_per_org():
    now = [1000.0]
    cache = TTLCache(ttl=600, clock=lambda: now[0])
    cache.put("1", "devices", [1])
    assert cache.get("1", "devices")[0] == [1]
    now[0] += 599
    assert cache.get("1", "devices")[0] == [1]
    now[0] += 2
    assert cache.get("1", "devices") == (None, None)
    cache.put("1", "devices", [1])
    cache.put("2", "devices", [2])
    assert cache.clear("1") == 1
    assert cache.get("2", "devices")[0] == [2]


def test_get_or_fetch_reports_cache_hits():
    cache = TTLCache()
    calls = []
    value, hit = cache.get_or_fetch("1", "x", lambda: calls.append(1) or "v")
    assert (value, hit) == ("v", False)
    value, hit = cache.get_or_fetch("1", "x", lambda: calls.append(1) or "v")
    assert (value, hit) == ("v", True)
    assert len(calls) == 1


def test_second_load_returns_the_running_task():
    release = threading.Event()

    def work(progress):
        progress.add_total(2)
        progress.advance("one")
        release.wait(2)
        progress.advance("two")
        return "finished"

    task, started = jobs.start("test", ["1"], work)
    assert started
    again, started_again = jobs.start("test", ["1"], work)
    assert again == task and not started_again
    release.set()
    assert jobs.wait_idle()
    snap = jobs.snapshot()
    assert snap["state"] == "done"
    assert snap["summary"] == "finished"
    assert snap["done"] == snap["total"] == 2


def test_failed_job_shows_one_sentence():
    def work(progress):
        raise RuntimeError("boom with details")

    jobs.start("test", ["1"], work)
    assert jobs.wait_idle()
    snap = jobs.snapshot()
    assert snap["state"] == "error"
    assert "application.log" in snap["error"]
