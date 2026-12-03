# server/klika/routes_v1.py
"""Projects, threads, messages (SSE), abort, confirm, files and remember."""
from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.responses import Response, StreamingResponse

from .auth import forbid_read_scope_on_task, require_write
from .engine import IMPLEMENTED_ENGINES, fast_echo
from .threads import ThreadStore

router = APIRouter(prefix="/v1")
MAX_TEXT = 100_000
FORM_OVERHEAD = 64 * 1024


class NewThread(BaseModel):
    engine: Literal["fast", "pi", "hermes"]
    mode: Literal["query", "task"]
    project_id: str | None = Field(default=None, max_length=64)
    selection: str | None = Field(default=None, max_length=MAX_TEXT)


class NewMessage(BaseModel):
    text: str = Field(max_length=MAX_TEXT)
    file_ids: list[str] = Field(default_factory=list, max_length=20)


class Confirmation(BaseModel):
    id: str = Field(max_length=100)
    approve: bool


class Remember(BaseModel):
    text: str = Field(min_length=1, max_length=MAX_TEXT)
    project_id: str | None = Field(default=None, max_length=64)


def _store(request: Request) -> ThreadStore:
    return request.app.state.threads


def _thread(request: Request, thread_id: str) -> dict[str, Any]:
    thread = _store(request).get(thread_id)
    if thread is None:
        raise HTTPException(404, "thread not found")
    return thread


@router.get("/projects")
def list_projects(request: Request, cursor: str | None = None) -> dict[str, Any]:
    if cursor is not None and not (cursor.isdigit() and len(cursor) < 9):
        raise HTTPException(400, "invalid cursor")
    return request.app.state.projects.page(cursor)


@router.post("/threads", status_code=201)
def create_thread(request: Request, body: NewThread) -> dict[str, Any]:
    if body.mode == "task":
        require_write(request)
        project = request.app.state.projects.find(body.project_id or "")
        if project is None or not project["task_ok"]:
            raise HTTPException(400, "task mode needs a project with task_ok")
    return _store(request).create(body.engine, body.mode, body.project_id, body.selection)


@router.get("/threads/{thread_id}")
def get_thread(request: Request, thread_id: str) -> dict[str, Any]:
    thread = _thread(request, thread_id)
    forbid_read_scope_on_task(request, thread)
    return thread


def _sse(event: str, data: dict[str, Any]) -> bytes:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n".encode()


@router.post("/threads/{thread_id}/messages")
async def post_message(request: Request, thread_id: str, body: NewMessage) -> StreamingResponse:
    thread = _thread(request, thread_id)
    forbid_read_scope_on_task(request, thread)
    if thread["engine"] not in IMPLEMENTED_ENGINES:
        raise HTTPException(501, f"engine '{thread['engine']}' is not implemented")
    files = request.app.state.files
    if not all(files.exists(thread_id, f) for f in body.file_ids):
        raise HTTPException(400, "unknown file_id")
    running: dict[str, asyncio.Event] = request.app.state.running
    if thread_id in running:
        raise HTTPException(409, "thread is already running")
    stop = running[thread_id] = asyncio.Event()
    store = _store(request)
    store.append(thread_id, "user", body.text, body.file_ids)

    async def stream() -> AsyncIterator[bytes]:
        answer: list[str] = []
        try:
            async for chunk in fast_echo(body.text):
                if stop.is_set():
                    break
                answer.append(chunk)
                yield _sse("delta", {"text": chunk})
                await asyncio.sleep(0.02)
            yield _sse("done", {})
        finally:
            running.pop(thread_id, None)
            store.append(thread_id, "assistant", "".join(answer))

    headers = {"Cache-Control": "no-store", "X-Accel-Buffering": "no"}
    return StreamingResponse(stream(), media_type="text/event-stream", headers=headers)


@router.post("/threads/{thread_id}/abort", status_code=204)
def abort(request: Request, thread_id: str) -> Response:
    forbid_read_scope_on_task(request, _thread(request, thread_id))
    event = request.app.state.running.get(thread_id)
    if event is not None:
        event.set()
    return Response(status_code=204)


@router.post("/threads/{thread_id}/confirm", dependencies=[Depends(require_write)])
def confirm(request: Request, thread_id: str, body: Confirmation) -> Response:
    _thread(request, thread_id)
    raise HTTPException(501, "confirmation is not implemented")


class _LimitedReceive:
    """Aborts an upload body once it exceeds the cap, before it is spooled to disk."""

    def __init__(self, receive: Any, limit: int) -> None:
        self.receive, self.limit, self.seen = receive, limit, 0

    async def __call__(self) -> Any:
        message = await self.receive()
        self.seen += len(message.get("body", b""))
        if self.seen > self.limit:
            raise HTTPException(413, "file too large")
        return message


@router.post("/threads/{thread_id}/files", status_code=201)
async def upload_file(request: Request, thread_id: str) -> dict[str, Any]:
    thread = await run_in_threadpool(_thread, request, thread_id)
    forbid_read_scope_on_task(request, thread)
    store = request.app.state.files
    limit = store.max_bytes + FORM_OVERHEAD
    if int(request.headers.get("content-length") or 0) > limit:
        raise HTTPException(413, "file too large")
    limited = request.__class__(request.scope, _LimitedReceive(request._receive, limit))
    form = await limited.form(max_files=1, max_fields=5)
    upload = form.get("file")
    if not isinstance(upload, UploadFile):
        raise HTTPException(400, "multipart field 'file' is required")
    try:
        meta = await store.save(thread_id, upload)
    except OverflowError:
        raise HTTPException(413, "file too large") from None
    finally:
        await form.close()
    return {k: meta[k] for k in ("file_id", "name", "size", "mime")}


@router.post("/remember", dependencies=[Depends(require_write)])
def remember(body: Remember) -> Response:
    raise HTTPException(501, "remember is not implemented")
