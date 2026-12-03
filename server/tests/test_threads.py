# server/tests/test_threads.py
import io
import json

import pytest
from conftest import make_env
from fastapi.testclient import TestClient

from klika.config import build_settings
from klika.main import create_app


def new_thread(client, headers, **kw):
    body = {"engine": "fast", "mode": "query", "project_id": None, "selection": None} | kw
    return client.post("/v1/threads", json=body, headers=headers)


def parse_sse(text):
    events = []
    for block in text.strip().split("\n\n"):
        lines = block.split("\n")
        events.append((lines[0].removeprefix("event: "), json.loads(lines[1].removeprefix("data: "))))
    return events


def test_create_and_get_thread(client, read_h):
    r = new_thread(client, read_h)
    assert r.status_code == 201
    t = r.json()
    assert t["engine"] == "fast" and len(t["id"]) == 32
    got = client.get(f"/v1/threads/{t['id']}", headers=read_h)
    assert got.status_code == 200 and got.json()["messages"] == []


def test_thread_validation(client, write_h):
    assert new_thread(client, write_h, engine="gpt").status_code == 422
    assert new_thread(client, write_h, mode="x").status_code == 422
    assert client.post("/v1/threads", json={}, headers=write_h).status_code == 422
    assert client.get("/v1/threads/..%2F..%2Fetc%2Fpasswd", headers=write_h).status_code == 404
    assert client.get("/v1/threads/" + "0" * 32, headers=write_h).status_code == 404


def test_task_mode_requires_write_scope(client, read_h, write_h):
    r = new_thread(client, read_h, mode="task", project_id="abc")
    assert r.status_code == 403
    r = new_thread(client, write_h, mode="task", project_id=None)
    assert r.status_code in (400, 502)  # no valid task project


def test_task_thread_blocked_for_read_scope(client, read_h, write_h, app):
    t = app.state.threads.create("fast", "task", "p", None)
    for method, path in (("GET", ""), ("POST", "/messages"), ("POST", "/abort"), ("POST", "/files")):
        kw = {"json": {"text": "x", "file_ids": []}} if path == "/messages" else {}
        r = client.request(method, f"/v1/threads/{t['id']}{path}", headers=read_h, **kw)
        assert r.status_code == 403, path
    assert client.get(f"/v1/threads/{t['id']}", headers=write_h).status_code == 200


def test_messages_sse_echo(client, read_h):
    t = new_thread(client, read_h).json()
    r = client.post(f"/v1/threads/{t['id']}/messages", json={"text": "ahoj svete", "file_ids": []}, headers=read_h)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
    events = parse_sse(r.text)
    assert events[-1] == ("done", {})
    assert "".join(d["text"] for n, d in events if n == "delta") == "Echo: ahoj svete"
    msgs = client.get(f"/v1/threads/{t['id']}", headers=read_h).json()["messages"]
    assert [m["role"] for m in msgs] == ["user", "assistant"] and msgs[1]["text"] == "Echo: ahoj svete"


@pytest.mark.parametrize("engine", ["pi", "hermes"])
def test_unimplemented_engines_501(client, write_h, engine):
    t = new_thread(client, write_h, engine=engine).json()
    r = client.post(f"/v1/threads/{t['id']}/messages", json={"text": "x", "file_ids": []}, headers=write_h)
    assert r.status_code == 501 and r.json()["error"] == "not_implemented"


def test_message_unknown_file_id_and_bad_body(client, write_h):
    t = new_thread(client, write_h).json()
    url = f"/v1/threads/{t['id']}/messages"
    assert client.post(url, json={"text": "x", "file_ids": ["f" * 32]}, headers=write_h).status_code == 400
    assert client.post(url, json={"file_ids": []}, headers=write_h).status_code == 422


def test_abort(client, write_h):
    t = new_thread(client, write_h).json()
    assert client.post(f"/v1/threads/{t['id']}/abort", headers=write_h).status_code == 204
    assert client.post("/v1/threads/" + "0" * 32 + "/abort", headers=write_h).status_code == 404


def test_confirm_stub_and_remember_scope(client, read_h, write_h):
    t = new_thread(client, write_h).json()
    url = f"/v1/threads/{t['id']}/confirm"
    assert client.post(url, json={"id": "c", "approve": True}, headers=read_h).status_code == 403
    assert client.post(url, json={"id": "c", "approve": True}, headers=write_h).status_code == 501
    body = {"text": "x", "project_id": None}
    assert client.post("/v1/remember", json=body, headers=read_h).status_code == 403
    r = client.post("/v1/remember", json=body, headers=write_h)
    assert r.status_code == 501 and r.json()["error"] == "not_implemented"


def upload(client, headers, tid, name="a.txt", data=b"hello", mime="text/plain"):
    return client.post(f"/v1/threads/{tid}/files", files={"file": (name, io.BytesIO(data), mime)}, headers=headers)


def test_upload_ok_and_use_in_message(client, write_h, settings):
    tid = new_thread(client, write_h).json()["id"]
    r = upload(client, write_h, tid)
    assert r.status_code == 201
    meta = r.json()
    assert set(meta) == {"file_id", "name", "size", "mime"} and meta["size"] == 5 and meta["name"] == "a.txt"
    assert (settings.data_dir / "files" / tid / meta["file_id"]).read_bytes() == b"hello"
    ok = client.post(f"/v1/threads/{tid}/messages", json={"text": "x", "file_ids": [meta["file_id"]]}, headers=write_h)
    assert ok.status_code == 200


@pytest.mark.parametrize("name", ["../../../etc/passwd", "..\\..\\x.txt", "/abs/path.txt", "a\x00b.txt", ".."])
def test_upload_path_traversal_names_sanitized(client, write_h, settings, name):
    tid = new_thread(client, write_h).json()["id"]
    r = upload(client, write_h, tid, name=name)
    assert r.status_code == 201
    stored = r.json()
    assert "/" not in stored["name"] and "\\" not in stored["name"] and stored["name"] not in ("", "..", ".")
    root = settings.data_dir / "files"
    created = [p for p in settings.data_dir.rglob("*") if p.is_file() and p.name != "audit.jsonl"]
    assert created and all(root in p.parents or settings.data_dir / "threads" in p.parents for p in created)
    assert not (settings.data_dir.parent / "etc").exists()


def test_upload_bad_thread_ids(client, write_h):
    assert upload(client, write_h, "not-a-valid-id").status_code == 404
    assert upload(client, write_h, "..%2F..%2Fx").status_code in (404, 405)
    assert upload(client, write_h, "0" * 32).status_code == 404


def test_upload_empty_filename_rejected(client, write_h):
    tid = new_thread(client, write_h).json()["id"]
    assert upload(client, write_h, tid, name="").status_code == 400


def test_upload_requires_file_field(client, write_h):
    tid = new_thread(client, write_h).json()["id"]
    r = client.post(f"/v1/threads/{tid}/files", files={"other": ("a.txt", b"x")}, headers=write_h)
    assert r.status_code == 400


def test_upload_size_cap(tmp_path, write_h, monkeypatch):
    env = make_env(tmp_path)
    s = build_settings(env, tmp_path)
    object.__setattr__(s, "max_upload_bytes", 1000)
    c = TestClient(create_app(s), base_url="https://testserver")
    tid = new_thread(c, write_h).json()["id"]
    assert upload(c, write_h, tid, data=b"x" * 900).status_code == 201
    r = upload(c, write_h, tid, data=b"x" * (1000 + 70 * 1024))
    assert r.status_code == 413 and r.json()["error"] == "too_large"
    leftovers = list((s.data_dir / "files" / tid).iterdir())
    assert len(leftovers) == 2  # only the first successful upload (data + meta)


def test_upload_mime_sanitized(client, write_h):
    tid = new_thread(client, write_h).json()["id"]
    r = upload(client, write_h, tid, mime="text/html; charset=<script>")
    assert r.json()["mime"] == "text/html"
    r = upload(client, write_h, tid, mime="x y z")
    assert r.json()["mime"] == "application/octet-stream"
