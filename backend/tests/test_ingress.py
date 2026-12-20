from importlib import import_module

import pytest
from starlette.requests import Request


def request(peer, headers=()):
    return Request({"type": "http", "client": (peer, 1234),
                    "headers": [(k.lower().encode(), v.encode()) for k, v in headers]})


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setenv("FIREBASE_PROJECT_ID", "demo-cynaptics")
    monkeypatch.setenv("SUPER_ADMIN_EMAIL", "owner@iiti.ac.in")
    return import_module("app.main")


def test_tunnel_uses_cloudflare_address(api, monkeypatch):
    monkeypatch.setattr(api.cfg, "public_access_mode", "tunnel")
    assert api.client_ip(request("172.18.0.5", [("CF-Connecting-IP", "103.21.4.9")])) == "103.21.4.9"
    # A student-supplied X-Forwarded-For is ignored behind the tunnel.
    assert api.client_ip(request("172.18.0.5", [("X-Forwarded-For", "1.2.3.4")])) == "172.18.0.5"
    assert api.client_ip(request("172.18.0.5", [("CF-Connecting-IP", "not-an-ip")])) == "172.18.0.5"


def test_caddy_uses_last_forwarded_address(api, monkeypatch):
    monkeypatch.setattr(api.cfg, "public_access_mode", "caddy")
    assert api.client_ip(request("172.18.0.6", [("X-Forwarded-For", "6.6.6.6, 2001:db8::1")])) == "2001:db8::1"


def test_direct_mode_uses_peer(api, monkeypatch):
    monkeypatch.setattr(api.cfg, "public_access_mode", "")
    assert api.client_ip(request("127.0.0.1", [("CF-Connecting-IP", "103.21.4.9")])) == "127.0.0.1"


def test_minute_buckets(api, monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(api.time, "monotonic", lambda: clock[0])
    buckets = api.MinuteBuckets()
    for _ in range(3):
        buckets.take("uid:a", 3)
    with pytest.raises(api.HTTPException) as denied:
        buckets.take("uid:a", 3)
    assert denied.value.status_code == 429 and denied.value.headers["Retry-After"] == "21"
    buckets.take("uid:b", 3)
    clock[0] += 20
    buckets.take("uid:a", 3)
    clock[0] += 200
    buckets.take("uid:c", 3)
    assert set(buckets.state) == {"uid:c"}
