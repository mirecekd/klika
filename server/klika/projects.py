# server/klika/projects.py
"""Project list built from agentmemory sessions: latest session per repo, cached."""
from __future__ import annotations

import hashlib
import subprocess
import threading
import time
from pathlib import Path
from typing import Any

import httpx

from .config import Settings

PAGE_SIZE = 10
CACHE_SECONDS = 60
FETCH_TIMEOUT = 5


class UpstreamError(Exception):
    """agentmemory is unreachable or returned garbage (message has no secrets)."""


def repo_root(cwd: str) -> str:
    """Resolve a git worktree or subdirectory to the main repository root."""
    if not cwd or not Path(cwd).is_dir():
        return cwd
    try:
        out = subprocess.run(
            ["git", "-C", cwd, "rev-parse", "--git-common-dir"],
            capture_output=True, text=True, timeout=3, check=True,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return cwd
    common = Path(out) if Path(out).is_absolute() else Path(cwd) / out
    common = Path(common).resolve()
    return str(common.parent) if common.name == ".git" else cwd


def project_id(root: str) -> str:
    return hashlib.sha256(root.encode()).hexdigest()[:12]


class ProjectIndex:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._lock = threading.Lock()
        self._items: list[dict[str, Any]] = []
        self._loaded_at = 0.0

    def _fetch_sessions(self) -> list[dict[str, Any]]:
        s = self._settings
        headers = {"Authorization": f"Bearer {s.agentmemory_secret}"} if s.agentmemory_secret else {}
        try:
            resp = httpx.get(f"{s.agentmemory_url}/agentmemory/sessions", headers=headers, timeout=FETCH_TIMEOUT)
            resp.raise_for_status()
            data = resp.json()
            sessions = data["sessions"] if isinstance(data, dict) else data
            return [x for x in sessions if isinstance(x, dict)]
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
            raise UpstreamError(f"agentmemory unavailable ({type(exc).__name__})") from None

    def _build(self) -> list[dict[str, Any]]:
        excluded = set(self._settings.task_exclude)
        roots: dict[str, str] = {}
        groups: dict[str, dict[str, Any]] = {}
        for sess in self._fetch_sessions():
            cwd = str(sess.get("cwd") or "")
            if cwd not in roots:
                roots[cwd] = repo_root(cwd)
            root = roots[cwd]
            key = root or f"project:{sess.get('project', '')}"
            stamp = str(sess.get("updatedAt") or sess.get("endedAt") or sess.get("startedAt") or "")
            group = groups.setdefault(key, {"root": root, "name": sess.get("project") or "", "last": "", "active": False})
            group["active"] = group["active"] or sess.get("status") == "active"
            if stamp >= group["last"]:
                group["last"] = stamp
        items = []
        for key, g in groups.items():
            root = g["root"]
            items.append({
                "id": project_id(key),
                "name": Path(root).name if root else str(g["name"] or "unknown"),
                "cwd": root,
                "last_active": g["last"],
                "active": g["active"],
                "task_ok": bool(root) and Path(root).is_dir() and root.rstrip("/") not in excluded,
            })
        items.sort(key=lambda i: i["last_active"], reverse=True)
        return items

    def all(self) -> list[dict[str, Any]]:
        with self._lock:
            if time.monotonic() - self._loaded_at > CACHE_SECONDS or not self._loaded_at:
                try:
                    self._items = self._build()
                    self._loaded_at = time.monotonic()
                except UpstreamError:
                    if not self._loaded_at:
                        raise
            return self._items

    def find(self, project: str) -> dict[str, Any] | None:
        return next((i for i in self.all() if i["id"] == project), None)

    def page(self, cursor: str | None) -> dict[str, Any]:
        offset = int(cursor) if cursor else 0
        items = self.all()
        nxt = offset + PAGE_SIZE
        return {"items": items[offset:nxt], "next_cursor": str(nxt) if nxt < len(items) else None}
