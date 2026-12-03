# server/tests/test_startup.py
import pytest
from conftest import WRITE_TOKEN, make_env

from klika.config import ConfigError, build_settings


def test_startup_refuses_missing_token(tmp_path):
    env = {k: v for k, v in make_env(tmp_path).items() if not k.startswith("TOKEN_")}
    with pytest.raises(ConfigError, match="no TOKEN"):
        build_settings(env, tmp_path)


@pytest.mark.parametrize("bad", ["", "abc123", "x" * 31])
def test_startup_refuses_short_token(tmp_path, bad):
    env = make_env(tmp_path) | {"TOKEN_PHONE": bad}
    with pytest.raises(ConfigError) as exc:
        build_settings(env, tmp_path)
    assert bad not in str(exc.value) or bad == ""


@pytest.mark.parametrize("scope", ["", "admin", "WRITE ", "rw"])
def test_startup_refuses_bad_scope(tmp_path, scope):
    env = make_env(tmp_path) | {"TOKEN_PHONE_SCOPE": scope}
    with pytest.raises(ConfigError):
        build_settings(env, tmp_path)


def test_startup_refuses_missing_scope(tmp_path):
    env = make_env(tmp_path)
    del env["TOKEN_WATCH_SCOPE"]
    with pytest.raises(ConfigError):
        build_settings(env, tmp_path)


def test_startup_refuses_duplicate_token(tmp_path):
    env = make_env(tmp_path) | {"TOKEN_WATCH": WRITE_TOKEN}
    with pytest.raises(ConfigError):
        build_settings(env, tmp_path)


def test_env_file_override_and_refusal(tmp_path, monkeypatch):
    from klika.config import load_settings
    f = tmp_path / "x.env"
    f.write_text(f"TOKEN_A={'a' * 40}\nTOKEN_A_SCOPE=read\nKLIKA_DATA_DIR={tmp_path / 'd'}\n")
    monkeypatch.setenv("KLIKA_ENV_FILE", str(f))
    for k in list(__import__("os").environ):
        if k.startswith("TOKEN_"):
            monkeypatch.delenv(k)
    assert load_settings().tokens[0].device == "a"
    f.write_text("KLIKA_PORT=1\n")
    with pytest.raises(ConfigError):
        load_settings()
    monkeypatch.setenv("KLIKA_ENV_FILE", str(tmp_path / "missing.env"))
    with pytest.raises(ConfigError):
        load_settings()
