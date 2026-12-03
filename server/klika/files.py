# server/klika/files.py
"""Upload storage under data/files/<thread_id>/<file_id>; user names never touch the file system."""
from __future__ import annotations

import json
import re
import uuid
from pathlib import Path
from typing import Any

from starlette.datastructures import UploadFile

from .threads import ID_RE

MAX_NAME_CHARS = 100
COPY_CHUNK = 1024 * 1024
MIME_RE = re.compile(r"^[a-z0-9][a-z0-9!#$&^_.+-]{0,60}/[a-z0-9][a-z0-9!#$&^_.+-]{0,60}$")


def sanitize_name(raw: str | None) -> str:
    name = re.split(r"[\\/]", raw or "")[-1]
    name = re.sub(r"[^A-Za-z0-9._ -]", "_", name).strip(" .")
    return name[:MAX_NAME_CHARS] or "upload"


def safe_mime(raw: str | None) -> str:
    mime = (raw or "").split(";")[0].strip().lower()
    return mime if MIME_RE.match(mime) else "application/octet-stream"


class FileStore:
    def __init__(self, data_dir: Path, max_bytes: int) -> None:
        self.root = data_dir / "files"
        self.max_bytes = max_bytes

    def _dir(self, thread_id: str) -> Path:
        if not ID_RE.match(thread_id):
            raise ValueError("bad thread id")
        return self.root / thread_id

    async def save(self, thread_id: str, upload: UploadFile) -> dict[str, Any]:
        """Copy the upload to disk; raises OverflowError past the size cap."""
        folder = self._dir(thread_id)
        folder.mkdir(parents=True, exist_ok=True)
        file_id = uuid.uuid4().hex
        target = folder / file_id
        size = 0
        try:
            with target.open("wb") as out:
                while chunk := await upload.read(COPY_CHUNK):
                    size += len(chunk)
                    if size > self.max_bytes:
                        raise OverflowError
                    out.write(chunk)
        except BaseException:
            target.unlink(missing_ok=True)
            raise
        meta = {"file_id": file_id, "name": sanitize_name(upload.filename), "size": size,
                "mime": safe_mime(upload.content_type)}
        (folder / f"{file_id}.json").write_text(json.dumps(meta), encoding="utf-8")
        return meta

    def exists(self, thread_id: str, file_id: str) -> bool:
        return bool(ID_RE.match(file_id)) and (self._dir(thread_id) / f"{file_id}.json").is_file()
