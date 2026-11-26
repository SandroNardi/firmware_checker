import gzip
import json
import threading
import time
import urllib.error
import urllib.request

import pytest

import server
from app import jobs
from tests.conftest import TEST_KEY
from tests.fakes import api_error


@pytest.fixture
def running(fake):
    httpd = server.LocalServer(("127.0.0.1", 0), server.Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield httpd
    httpd.shutdown()
    httpd.server_close()


def _call(httpd, path, method="GET", body=None, headers=None):
    port = httpd.server_address[1]
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=data, method=method)
    request.add_header("Host", f"127.0.0.1:{port}")
    if method != "GET":
        request.add_header("Origin", f"http://127.0.0.1:{port}")
        request.add_header("Content-Type", "application/json")
    for name, value in (headers or {}).items():
        request.add_header(name, value)
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            raw = response.read()
            if response.headers.get("Content-Encoding") == "gzip":
                raw = gzip.decompress(raw)
            return response.status, raw, response.headers
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read(), exc.headers


def test_page_and_static_files_are_served_with_csp(running):
    status, raw, headers = _call(running, "/")
    assert status == 200 and b"Firmware Control Center" in raw
    assert "script-src 'self'" in headers["Content-Security-Policy"]
    for name in ("rules.js", "app.js"):
        status, _, headers = _call(running, f"/static/{name}")
        assert status == 200 and headers["Content-Type"].startswith("text/javascript")
    status, raw, headers = _call(running, "/favicon.ico")
    assert status == 200 and headers["Content-Type"] == "image/png"
    assert _call(running, "/static/../server.py")[0] == 404


def test_status_never_returns_the_key(running):
    status, raw, _ = _call(running, "/api/status")
    assert status == 200
    assert TEST_KEY not in raw.decode()
    assert json.loads(raw)["allowWrites"] is False


def test_cross_origin_post_is_refused(running):
    status, _raw, _ = _call(running, "/api/load", "POST", {"orgIds": ["100"]}, {"Origin": "http://evil.example"})
    assert status == 403


def test_load_progress_bundle_flow(running, fake):
    def admins_forbidden(org_id, **kwargs):
        raise api_error(403)

    fake.organizations.getOrganizationAdmins = admins_forbidden
    status, raw, _ = _call(running, "/api/load", "POST", {"orgIds": ["100"], "force": False})
    assert status == 202
    assert jobs.wait_idle(10)
    progress = json.loads(_call(running, "/api/progress")[1])
    assert progress["state"] == "done", progress
    assert progress["done"] == progress["total"] > 0
    status, raw, _ = _call(running, "/api/bundle?org=100", headers={"Accept-Encoding": "gzip"})
    assert status == 200
    bundle = json.loads(raw)
    assert len(bundle["devices"]) == 6
    assert bundle["unavailable"] == ["admins"]

    calls_before = len(fake.calls)
    _call(running, "/api/load", "POST", {"orgIds": ["100"]})
    assert jobs.wait_idle(10)
    assert len(fake.calls) == calls_before

    status, raw, _ = _call(running, "/api/uptime?org=100")
    assert status == 200 and "AAAA-0001" in json.loads(raw)["devices"]


def test_writes_route_refused_in_read_only_mode(running):
    status, raw, _ = _call(running, "/api/writes/token", "POST", {"kind": "scheduled", "orgId": "100", "networkId": "N_1", "product": "appliance"})
    assert status == 403
    assert "--allow-writes" in json.loads(raw)["error"]
