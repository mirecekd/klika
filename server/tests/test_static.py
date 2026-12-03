# server/tests/test_static.py
import pytest

from klika.static import is_public_shell


@pytest.fixture
def dist(settings):
    d = settings.panel_dist
    (d / "assets").mkdir(parents=True)
    (d / "icons").mkdir()
    (d / "index.html").write_text("<html>panel</html>")
    (d / "assets" / "app.js").write_text("console.log(1)")
    (d / "icons" / "i.png").write_text("png")
    (d / "manifest.webmanifest").write_text("{}")
    (d / "sw.js").write_text("//sw")
    (d / "private.txt").write_text("private")
    (d.parent / "secret.txt").write_text("secret")
    return d


SHELL = ("/", "/index.html", "/assets/app.js", "/icons/i.png", "/manifest.webmanifest", "/sw.js")


@pytest.mark.parametrize("path", SHELL)
def test_shell_files_public_without_token(client, dist, path):
    r = client.get(path)
    assert r.status_code == 200
    assert "frame-ancestors" in r.headers["content-security-policy"]
    assert client.head(path).status_code == 200


def test_shell_content(client, dist):
    assert client.get("/").text == "<html>panel</html>"
    assert client.get("/assets/app.js").text == "console.log(1)"


@pytest.mark.parametrize("path", [
    "/some/spa/route", "/assets/does-not-exist", "/icons/nope.png", "/assets/", "/assets", "/private.txt",
    "/assets/../private.txt", "/../secret.txt", "/%2e%2e/secret.txt", "/..%2fsecret.txt",
    "/assets/../../secret.txt", "/v1/me", "/v1/unknown", "/openapi.json", "/docs",
])
def test_everything_else_401_without_token(client, dist, path):
    r = client.get(path)
    assert r.status_code == 401
    assert "secret" not in r.text and "panel" not in r.text


def test_non_get_on_shell_stays_gated(client, dist):
    assert client.post("/").status_code == 401
    assert client.post("/sw.js").status_code == 401


def test_shell_bad_token_not_counted_by_limiter(client, dist, app):
    bad = {"Authorization": "Bearer nope-nope-nope"}
    for _ in range(30):
        assert client.get("/", headers=bad).status_code == 200
        assert client.get("/assets/app.js", headers=bad).status_code == 200
    assert app.state.auth.limiter.retry_after("testclient") == 0
    assert client.get("/v1/me", headers=bad).status_code == 401


def test_shell_not_audited(client, dist, settings):
    client.get("/")
    client.get("/assets/app.js")
    assert not (settings.data_dir / "audit.jsonl").exists() or (settings.data_dir / "audit.jsonl").read_text() == ""


def test_is_public_shell_rejects_non_files(dist):
    assert is_public_shell(dist, "GET", "/")
    assert not is_public_shell(dist, "POST", "/")
    assert not is_public_shell(dist, "GET", "/assets/../index.html")
    assert not is_public_shell(dist, "GET", "/assets/\x00")


def test_panel_spa_fallback_with_token(client, dist, read_h):
    assert client.get("/some/spa/route", headers=read_h).text == "<html>panel</html>"
    assert client.get("/assets/app.js", headers=read_h).text == "console.log(1)"
    assert client.get("/private.txt", headers=read_h).text == "private"


def test_panel_no_traversal_with_token(client, dist, read_h):
    for p in ("/../secret.txt", "/%2e%2e/secret.txt", "/..%2fsecret.txt", "/assets/../../secret.txt"):
        assert "secret" not in client.get(p, headers=read_h).text


def test_api_paths_never_fall_back_to_spa(client, dist, read_h):
    assert client.get("/v1/unknown", headers=read_h).status_code == 404


def test_missing_dist_is_404_with_token_401_without(client, read_h):
    assert client.get("/", headers=read_h).status_code == 404
    assert client.get("/").status_code == 401
