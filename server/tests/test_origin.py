# server/tests/test_origin.py
import importlib

import pytest
from conftest import ORIGIN, make_env
from fastapi.testclient import TestClient

import klika.main as main
from klika.config import build_settings
from klika.main import create_app


def _client(tmp_path, **extra):
    env = {k: v for k, v in make_env(tmp_path).items() if k != "KLIKA_ORIGIN"} | extra
    app = create_app(build_settings(env, tmp_path))
    return TestClient(app, base_url="https://testserver", raise_server_exceptions=False)


def _post(client, write_h, origin=None, **headers):
    h = {**write_h, **headers}
    if origin is not None:
        h["Origin"] = origin
    return client.post("/v1/logout", headers=h).status_code


def test_configured_origin_exact_match(tmp_path, write_h):
    c = _client(tmp_path, KLIKA_ORIGIN=ORIGIN + "/")
    assert _post(c, write_h, ORIGIN) == 204
    assert _post(c, write_h, "https://testserver") == 403  # Host match is not enough
    assert _post(c, write_h, "https://evil.example") == 403
    assert _post(c, write_h) == 204  # no Origin header (non-browser client)


def test_unset_origin_compares_with_host(tmp_path, write_h):
    c = _client(tmp_path)
    assert _post(c, write_h, "https://testserver") == 204
    assert _post(c, write_h, "https://evil.example") == 403
    assert _post(c, write_h, "https://testserver.evil.example") == 403
    assert _post(c, write_h, "null") == 403
    assert _post(c, write_h) == 204


def test_unset_origin_prefers_forwarded_host(tmp_path, write_h):
    c = _client(tmp_path)
    fwd = {"X-Forwarded-Host": "klika.example.com"}
    assert _post(c, write_h, "https://klika.example.com", **fwd) == 204
    assert _post(c, write_h, "https://testserver", **fwd) == 403
    assert _post(c, write_h, "https://klika.example.com") == 403


@pytest.mark.parametrize("value", ["", "   "])
def test_blank_origin_env_means_unset(tmp_path, value):
    assert build_settings(make_env(tmp_path) | {"KLIKA_ORIGIN": value}, tmp_path).origin is None


def test_host_defaults_and_override(tmp_path):
    assert build_settings(make_env(tmp_path), tmp_path).host == "127.0.0.1"
    assert build_settings(make_env(tmp_path) | {"KLIKA_HOST": "0.0.0.0"}, tmp_path).host == "0.0.0.0"  # noqa: S104


def test_healthz_version_env_override(tmp_path, monkeypatch):
    monkeypatch.setenv("KLIKA_VERSION", "9.9.9")
    importlib.reload(main)
    try:
        c = TestClient(main.create_app(build_settings(make_env(tmp_path), tmp_path)))
        assert c.get("/healthz").json() == {"ok": True, "version": "9.9.9"}
    finally:
        monkeypatch.delenv("KLIKA_VERSION")
        importlib.reload(main)
