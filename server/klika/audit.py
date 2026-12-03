# server/klika/audit.py
"""Append-only audit log: device, time, route, outcome. Never tokens, never query strings."""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

MAX_LOG_BYTES = 20 * 1024 * 1024
MAX_PATH_CHARS = 200


class AuditLog:
    def __init__(self, path: Path) -> None:
        self._path = path
        self._lock = threading.Lock()
        path.parent.mkdir(parents=True, exist_ok=True)

    def record(self, device: str | None, method: str, path: str, status: int, ip: str) -> None:
        outcome = "ok" if status < 400 else "denied" if status in (401, 403, 429) else "error"
        line = json.dumps(
            {
                "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                "device": device,
                "ip": ip,
                "method": method,
                "route": path[:MAX_PATH_CHARS],
                "status": status,
                "outcome": outcome,
            },
            ensure_ascii=True,
        )
        with self._lock:
            if self._path.exists() and self._path.stat().st_size > MAX_LOG_BYTES:
                return
            with self._path.open("a", encoding="utf-8") as fh:
                fh.write(line + "\n")
