# server/tests/conftest.py
import pytest
from fastapi.testclient import TestClient

from klika.config import build_settings
from klika.main import create_app

WRITE_TOKEN = "w" * 20 + "WRITE-token-for-tests-0123456789"
READ_TOKEN = "r" * 20 + "READ-token-for-tests-0123456789"
ORIGIN = "https://klika.example.com"


def make_env(tmp_path):
    return {
        "KLIKA_DATA_DIR": str(tmp_path / "data"),
        "KLIKA_PANEL_DIST": str(tmp_path / "dist"),
        "KLIKA_AGENTMEMORY_ENV": str(tmp_path / "none.env"),
        "KLIKA_ORIGIN": ORIGIN,
        "TOKEN_PHONE": WRITE_TOKEN,
        "TOKEN_PHONE_SCOPE": "write",
        "TOKEN_WATCH": READ_TOKEN,
        "TOKEN_WATCH_SCOPE": "read",
    }


@pytest.fixture
def settings(tmp_path):
    return build_settings(make_env(tmp_path), tmp_path)


@pytest.fixture
def app(settings):
    return create_app(settings)


@pytest.fixture
def client(app):
    # https base so the Secure cookie is stored by the test client
    return TestClient(app, base_url="https://testserver", raise_server_exceptions=False)


@pytest.fixture
def write_h():
    return {"Authorization": f"Bearer {WRITE_TOKEN}"}


@pytest.fixture
def read_h():
    return {"Authorization": f"Bearer {READ_TOKEN}"}
