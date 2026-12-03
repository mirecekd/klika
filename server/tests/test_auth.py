# server/tests/test_auth.py
import json
import logging

import pytest
from conftest import READ_TOKEN, WRITE_TOKEN

ROUTES = [
    ("GET", "/"), ("GET", "/index.html"), ("GET", "/assets/app.js"), ("GET", "/nope/unknown"),
    ("GET", "/v1/me"), ("GET", "/v1/projects"), ("GET", "/v1/threads/x"), ("POST", "/v1/threads"),
    ("POST", "/v1/threads/x/messages"), ("POST", "/v1/threads/x/abort"), ("POST", "/v1/remember"),
    ("POST", "/v1/logout"), ("DELETE", "/v1/anything"), ("GET", "/openapi.json"), ("GET", "/docs"),
]


@pytest.mark.parametrize("method,path", ROUTES)
def test_no_token_is_401_everywhere(client, method, path):
    r = client.request(method, path)
    assert r.status_code == 401
    assert r.json()["error"] == "unauthorized"


@pytest.mark.parametrize("method,path", ROUTES)
def test_wrong_token_is_401_same_body(client, method, path):
    anon = client.request(method, path)
    r = client.request(method, path, headers={"Authorization": "Bearer " + "x" * 40})
    assert r.status_code == 401
    assert r.content == anon.content


def test_healthz_open(client):
    assert client.get("/healthz").status_code == 200


def test_bearer_ok(client, write_h):
    r = client.get("/v1/me", headers=write_h)
    assert r.status_code == 200
    assert r.json() == {"device": "phone", "scope": "write"}


def test_cookie_ok(client):
    client.cookies.set("klika_token", READ_TOKEN)
    assert client.get("/v1/me").json() == {"device": "watch", "scope": "read"}


def test_bearer_wins_over_cookie(client, write_h):
    client.cookies.set("klika_token", "bad" * 20)
    assert client.get("/v1/me", headers=write_h).status_code == 200


def test_query_string_token_rejected(client):
    assert client.get(f"/v1/me?t={WRITE_TOKEN}").status_code == 401
    assert client.get(f"/v1/me?token={WRITE_TOKEN}").status_code == 401
    assert client.get(f"/healthz?t={WRITE_TOKEN}").status_code == 200


def test_login_sets_cookie(client):
    r = client.post("/v1/login", json={"token": WRITE_TOKEN})
    assert r.status_code == 204
    cookie = r.headers["set-cookie"].lower()
    for part in ("klika_token=", "httponly", "secure", "samesite=strict", "path=/", "max-age=31536000"):
        assert part in cookie
    assert client.get("/v1/me").status_code == 200


def test_login_wrong_token_401(client):
    r = client.post("/v1/login", json={"token": "nope"})
    anon = client.get("/v1/me")
    assert r.status_code == 401 and r.content == anon.content
    assert client.post("/v1/login", content=b"not json").status_code == 401
    assert client.post("/v1/login", json={"token": 5}).status_code == 401


def test_login_link(client):
    r = client.get(f"/login?t={READ_TOKEN}", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/"
    assert r.headers["referrer-policy"] == "no-referrer"
    assert r.headers["cache-control"] == "no-store"
    assert "klika_token=" in r.headers["set-cookie"]
    assert client.get("/login?t=bad", follow_redirects=False).status_code == 401


def test_logout_clears_cookie(client, write_h):
    r = client.post("/v1/logout", headers=write_h)
    assert r.status_code == 204
    assert "klika_token=" in r.headers["set-cookie"] and "max-age=0" in r.headers["set-cookie"].lower()


def test_security_headers_on_every_response(client, write_h):
    for r in (client.get("/healthz"), client.get("/nope"), client.get("/v1/me", headers=write_h)):
        assert r.headers["x-content-type-options"] == "nosniff"
        assert r.headers["x-frame-options"] == "DENY"
        assert r.headers["referrer-policy"] == "no-referrer"
        assert "frame-ancestors 'none'" in r.headers["content-security-policy"]


def test_origin_check(client, write_h):
    bad = client.post("/v1/logout", headers={**write_h, "Origin": "https://evil.example"})
    assert bad.status_code == 403
    ok = client.post("/v1/logout", headers={**write_h, "Origin": "https://klika.example.com"})
    assert ok.status_code == 204
    assert client.post("/v1/logout", headers=write_h).status_code == 204


def test_limiter_429_after_10_failures(client, write_h):
    h = {"X-Forwarded-For": "203.0.113.9", "Authorization": "Bearer " + "z" * 40}
    for _ in range(10):
        assert client.get("/v1/me", headers=h).status_code == 401
    r = client.get("/v1/me", headers=h)
    assert r.status_code == 429 and int(r.headers["retry-after"]) > 800
    # locked even with a valid token, but other IPs are unaffected
    assert client.get("/v1/me", headers={**write_h, "X-Forwarded-For": "203.0.113.9"}).status_code == 429
    assert client.get("/v1/me", headers={**write_h, "X-Forwarded-For": "203.0.113.10"}).status_code == 200


def test_limiter_counts_login_failures(client):
    h = {"X-Forwarded-For": "198.51.100.1"}
    for _ in range(10):
        client.post("/v1/login", json={"token": "bad"}, headers=h)
    assert client.post("/v1/login", json={"token": WRITE_TOKEN}, headers=h).status_code == 429


def test_limiter_window_expires():
    from klika.limiter import BruteForceLimiter
    now = [0.0]
    lim = BruteForceLimiter(clock=lambda: now[0])
    for _ in range(10):
        lim.record_failure("1.1.1.1")
    assert lim.retry_after("1.1.1.1") > 0
    now[0] = 901
    assert lim.retry_after("1.1.1.1") == 0
    for _ in range(9):
        lim.record_failure("2.2.2.2")
    now[0] += 601
    lim.record_failure("2.2.2.2")
    assert lim.retry_after("2.2.2.2") == 0


def test_xff_last_entry_used(client, write_h):
    h = {"X-Forwarded-For": "1.2.3.4, 203.0.113.50", "Authorization": "Bearer " + "q" * 40}
    for _ in range(10):
        client.get("/v1/me", headers=h)
    spoof = {**write_h, "X-Forwarded-For": "9.9.9.9, 203.0.113.50"}
    assert client.get("/v1/me", headers=spoof).status_code == 429


def test_audit_log_has_no_tokens(client, write_h, settings):
    client.get("/v1/me", headers=write_h)
    client.get(f"/v1/me?t={WRITE_TOKEN}")
    client.get("/v1/me", headers={"Authorization": "Bearer " + "y" * 40})
    text = (settings.data_dir / "audit.jsonl").read_text()
    lines = [json.loads(x) for x in text.splitlines()]
    assert any(x["device"] == "phone" and x["outcome"] == "ok" for x in lines)
    assert any(x["outcome"] == "denied" for x in lines)
    assert WRITE_TOKEN not in text and READ_TOKEN not in text and "y" * 40 not in text


def test_tokens_never_in_bodies_or_logs(client, write_h, caplog):
    caplog.set_level(logging.DEBUG)
    bodies = [
        client.get("/v1/me", headers=write_h).text,
        client.get(f"/v1/me?t={WRITE_TOKEN}").text,
        client.post("/v1/login", json={"token": WRITE_TOKEN}).text,
        client.post("/v1/login", json={"token": "bad" * 20}).text,
        client.get("/healthz").text,
        client.get("/login?t=" + READ_TOKEN, follow_redirects=False).text,
    ]
    # httpx logs the test client's own request URLs; only the server's loggers matter here
    server_logs = "\n".join(r.getMessage() for r in caplog.records if not r.name.startswith(("httpx", "asyncio")))
    blob = "\n".join(bodies) + server_logs
    assert WRITE_TOKEN not in blob and READ_TOKEN not in blob and "bad" * 20 not in blob


def test_read_scope_forbidden_on_write_routes(client, read_h):
    assert client.post("/v1/remember", json={"text": "x", "project_id": None}, headers=read_h).status_code == 403


def test_unknown_route_with_valid_token_is_404(client, write_h):
    assert client.get("/nope", headers=write_h).status_code == 404
