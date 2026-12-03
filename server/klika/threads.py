# server/klika/threads.py
"""Thread storage: one JSON file per thread under data/threads (ids are validated uuid hex)."""
from __future__ import annotations

import json
import os
import re
import threading
import time
import uuid
from pathlib import Path
from typing import Any

ID_RE = re.compile(r"^[0-9a-f]{32}$")


class ThreadStore:
    def __init__(self, data_dir: Path) -> None:
        self.dir = data_dir / "threads"
        self.dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def _path(self, thread_id: str) -> Path | None:
        return self.dir / f"{thread_id}.json" if ID_RE.match(thread_id) else None

    def create(self, engine: str, mode: str, project_id: str | None, selection: str | None) -> dict[str, Any]:
        thread = {
            "id": uuid.uuid4().hex, "engine": engine, "mode": mode, "project_id": project_id,
            "selection": selection, "created_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "messages": [],
        }
        self._write(thread)
        return thread

    def get(self, thread_id: str) -> dict[str, Any] | None:
        path = self._path(thread_id)
        if path is None or not path.is_file():
            return None
        with self._lock:
            return json.loads(path.read_text(encoding="utf-8"))

    def append(self, thread_id: str, role: str, text: str, file_ids: list[str] | None = None) -> None:
        with self._lock:
            path = self._path(thread_id)
            if path is None:
                return
            thread = json.loads(path.read_text(encoding="utf-8"))
            thread["messages"].append(
                {"role": role, "text": text, "file_ids": file_ids or [], "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
            )
            self._write_unlocked(path, thread)

    def _write(self, thread: dict[str, Any]) -> None:
        with self._lock:
            self._write_unlocked(self.dir / f"{thread['id']}.json", thread)

    @staticmethod
    def _write_unlocked(path: Path, thread: dict[str, Any]) -> None:
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(thread, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, path)
