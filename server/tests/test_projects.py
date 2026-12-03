# server/tests/test_projects.py
import json
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
from conftest import make_env
from fastapi.testclient import TestClient

from klika.config import build_settings
from klika.main import create_app

SECRET = "agentmemory-secret-for-tests"  # noqa: S105


@pytest.fixture
def upstream(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    git = ["git", "-c", "user.email=a@b.c", "-c", "user.name=t"]
    subprocess.run([*git, "init", "-q", str(repo)], check=True)
    subprocess.run([*git, "-C", str(repo), "commit", "-q", "--allow-empty", "-m", "i"], check=True)
    wt = tmp_path / "wt"
    subprocess.run([*git, "-C", str(repo), "worktree", "add", "-q", str(wt), "-b", "x"], check=True)
    gone = tmp_path / "gone"
    sessions = [
        {"id": "1", "cwd": str(repo), "project": "repo", "status": "completed", "updatedAt": "2026-01-01T00:00:00Z"},
        {"id": "2", "cwd": str(wt), "project": "wt", "status": "active", "updatedAt": "2026-02-01T00:00:00Z"},
        {"id": "3", "cwd": str(gone), "project": "gone", "status": "completed", "updatedAt": "2026-03-01T00:00:00Z"},
        {"id": "4", "cwd": str(Path.home()), "project": "home", "status": "completed", "updatedAt": "2026-04-01T00:00:00Z"},
        {"id": "5", "cwd": "", "project": "nocwd", "status": "completed", "updatedAt": "2026-05-01T00:00:00Z"},
    ]
    sessions += [{"id": f"p{i}", "cwd": str(tmp_path / f"p{i}"), "project": f"p{i}", "status": "completed",
                  "updatedAt": f"2025-01-{i + 1:02d}T00:00:00Z"} for i in range(14)]
    calls = []

    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            calls.append((self.path, self.headers.get("Authorization")))
            body = json.dumps({"sessions": sessions, "nextCursor": None}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format, *args):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield {"url": f"http://127.0.0.1:{srv.server_port}", "repo": repo, "calls": calls}
    srv.shutdown()


@pytest.fixture
def pclient(tmp_path, upstream, monkeypatch):
    env = make_env(tmp_path) | {"KLIKA_AGENTMEMORY_URL": upstream["url"], "AGENTMEMORY_SECRET": SECRET}
    env["KLIKA_TASK_EXCLUDE"] = str(Path.home())
    return TestClient(create_app(build_settings(env, tmp_path)), base_url="https://testserver")


def test_projects_grouping_and_flags(pclient, write_h, upstream):
    r = pclient.get("/v1/projects", headers=write_h)
    assert r.status_code == 200
    body = r.json()
    assert len(body["items"]) == 10 and body["next_cursor"] == "10"
    by_name = {i["name"]: i for i in body["items"]}
    repo = by_name["repo"]
    assert repo["cwd"] == str(upstream["repo"].resolve()) and repo["active"] is True and repo["task_ok"] is True
    assert repo["last_active"] == "2026-02-01T00:00:00Z"  # worktree session merged into the repo
    assert "wt" not in by_name
    assert by_name["gone"]["task_ok"] is False
    assert by_name[Path.home().name]["task_ok"] is False
    assert by_name["nocwd"]["task_ok"] is False
    assert body["items"][0]["name"] == "nocwd"  # newest first
    assert set(repo) == {"id", "name", "cwd", "last_active", "active", "task_ok"}
    assert upstream["calls"][0] == ("/agentmemory/sessions", f"Bearer {SECRET}")


def test_projects_paging_and_cache(pclient, write_h, upstream):
    first = pclient.get("/v1/projects", headers=write_h).json()
    second = pclient.get("/v1/projects?cursor=10", headers=write_h).json()
    assert len(second["items"]) == 8 and second["next_cursor"] is None  # 18 distinct projects
    assert not {i["id"] for i in first["items"]} & {i["id"] for i in second["items"]}
    assert len(upstream["calls"]) == 1  # cached
    assert pclient.get("/v1/projects?cursor=abc", headers=write_h).status_code == 400
    assert pclient.get("/v1/projects?cursor=-1", headers=write_h).status_code == 400


def test_projects_read_scope_allowed_secret_not_leaked(pclient, read_h):
    r = pclient.get("/v1/projects", headers=read_h)
    assert r.status_code == 200 and SECRET not in r.text


def test_projects_upstream_down_is_502(tmp_path, write_h):
    env = make_env(tmp_path) | {"KLIKA_AGENTMEMORY_URL": "http://127.0.0.1:1"}
    c = TestClient(create_app(build_settings(env, tmp_path)), base_url="https://testserver")
    r = c.get("/v1/projects", headers=write_h)
    assert r.status_code == 502 and r.json()["error"] == "upstream_unavailable"


def test_secret_from_agentmemory_env_file(tmp_path):
    f = tmp_path / "am.env"
    f.write_text("OTHER=1\nAGENTMEMORY_SECRET=from-file-secret\n")
    env = make_env(tmp_path) | {"KLIKA_AGENTMEMORY_ENV": str(f)}
    assert build_settings(env, tmp_path).agentmemory_secret == "from-file-secret"  # noqa: S105
    assert "from-file-secret" not in repr(build_settings(env, tmp_path))
