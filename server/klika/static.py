# server/klika/static.py
"""Serve panel/dist behind the auth gate, with SPA fallback to index.html."""
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from starlette.responses import FileResponse, Response

SHELL_FILES = frozenset({"/", "/index.html", "/manifest.webmanifest", "/sw.js"})
SHELL_DIRS = ("/assets/", "/icons/")


def resolve_inside(dist: Path, path: str) -> Path | None:
    """Existing file at `path` under dist, or None (missing, directory or escaping dist)."""
    try:
        candidate = (dist / path).resolve()
        return candidate if candidate.is_file() and candidate.is_relative_to(dist.resolve()) else None
    except (OSError, ValueError):
        return None


def is_public_shell(dist: Path, method: str, path: str) -> bool:
    """True only for GET/HEAD of an existing static shell file; the shell holds no secrets."""
    if method not in ("GET", "HEAD"):
        return False
    if path in SHELL_FILES:
        return resolve_inside(dist, path.lstrip("/") or "index.html") is not None
    for prefix in SHELL_DIRS:
        if path.startswith(prefix):  # must stay inside that subdirectory, so /assets/../x is not public
            found = resolve_inside(dist, path.lstrip("/"))
            return found is not None and found.is_relative_to((dist / prefix.strip("/")).resolve())
    return False


def mount_panel(app: FastAPI) -> None:
    @app.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
    async def panel(request: Request, path: str) -> Response:
        dist = request.app.state.settings.panel_dist.resolve()
        if path.startswith("v1/") or not (dist / "index.html").is_file():
            raise HTTPException(404, "not found")
        candidate = resolve_inside(dist, path) if path else None
        if candidate is not None:
            return FileResponse(candidate)
        return FileResponse(dist / "index.html", headers={"Cache-Control": "no-store"})
