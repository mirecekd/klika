# server/klika/main.py
"""Application factory. `klika.main:app` is built lazily so imports never need a config."""
from __future__ import annotations

import logging
import os

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import JSONResponse

from . import __version__
from .auth import Authenticator, AuthGateMiddleware
from .config import Settings, load_settings
from .files import FileStore
from .projects import ProjectIndex, UpstreamError
from .routes_auth import router as auth_router
from .routes_v1 import router as v1_router
from .security import SecurityHeadersMiddleware
from .static import mount_panel
from .threads import ThreadStore

VERSION = os.environ.get("KLIKA_VERSION") or __version__

_ERROR_CODES = {400: "bad_request", 401: "unauthorized", 403: "forbidden", 404: "not_found",
                405: "method_not_allowed", 413: "too_large", 422: "invalid_request", 501: "not_implemented"}


async def _http_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)
    code = _ERROR_CODES.get(exc.status_code, "error")
    return JSONResponse({"error": code, "message": str(exc.detail)}, status_code=exc.status_code)


async def _validation_error(_: Request, exc: Exception) -> JSONResponse:
    return JSONResponse({"error": "invalid_request", "message": "Invalid request body"}, status_code=422)


async def _upstream_error(_: Request, exc: Exception) -> JSONResponse:
    return JSONResponse({"error": "upstream_unavailable", "message": str(exc)}, status_code=502)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    app = FastAPI(title="KLIKA", version=VERSION, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.settings = settings
    app.state.auth = Authenticator(settings)
    app.state.projects = ProjectIndex(settings)
    app.state.threads = ThreadStore(settings.data_dir)
    app.state.files = FileStore(settings.data_dir, settings.max_upload_bytes)
    app.state.running = {}
    app.add_exception_handler(StarletteHTTPException, _http_error)
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(UpstreamError, _upstream_error)
    app.include_router(auth_router)
    app.include_router(v1_router)

    @app.get("/healthz")
    async def healthz() -> dict[str, object]:
        return {"ok": True, "version": VERSION}

    mount_panel(app)  # catch-all GET, must be registered last

    # Added in this order: the gate sits inside the security-headers wrapper.
    app.add_middleware(AuthGateMiddleware, auth=app.state.auth)
    app.add_middleware(SecurityHeadersMiddleware)
    return app


_app: FastAPI | None = None


def __getattr__(name: str) -> FastAPI:
    global _app
    if name != "app":
        raise AttributeError(name)
    if _app is None:
        logging.basicConfig(level=logging.INFO)
        _app = create_app()
    return _app
