# server/klika/auth.py
"""Authentication gate (pure ASGI, fail closed) and scope helpers."""
from __future__ import annotations

import hashlib
import hmac
import logging
from http.cookies import SimpleCookie

from fastapi import HTTPException, Request
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .audit import AuditLog
from .config import Settings, TokenEntry
from .limiter import BruteForceLimiter, client_ip
from .security import origin_allowed
from .static import is_public_shell

log = logging.getLogger("klika.auth")

COOKIE_NAME = "klika_token"
STATE_CHANGING = {"POST", "PUT", "DELETE", "PATCH"}
OPEN_ROUTES = {("GET", "/healthz"), ("GET", "/login"), ("POST", "/v1/login")}
UNAUTHORIZED = {"error": "unauthorized", "message": "Authentication required"}


class Authenticator:
    """Holds hashed tokens and the limiter; shared by the gate and login routes."""

    def __init__(self, settings: Settings) -> None:
        self.tokens: tuple[TokenEntry, ...] = settings.tokens
        self.origin = settings.origin
        self.panel_dist = settings.panel_dist
        self.limiter = BruteForceLimiter()
        self.audit = AuditLog(settings.data_dir / "audit.jsonl")

    def identify(self, token: str | None) -> TokenEntry | None:
        """Constant-time lookup: hash, then compare against every entry (no early exit)."""
        digest = hashlib.sha256((token or "").encode("utf-8", "replace")).digest()
        found: TokenEntry | None = None
        for entry in self.tokens:
            if hmac.compare_digest(digest, entry.digest) and token:
                found = entry
        return found


def extract_token(scope: Scope) -> str | None:
    """Bearer header first, then cookie. Never the query string."""
    headers = dict(scope["headers"])
    auth = headers.get(b"authorization", b"").decode("latin-1")
    if auth:
        scheme, _, value = auth.partition(" ")
        return value.strip() if scheme.lower() == "bearer" and value.strip() else None
    raw_cookie = headers.get(b"cookie", b"").decode("latin-1")
    if raw_cookie:
        jar: SimpleCookie = SimpleCookie()
        try:
            jar.load(raw_cookie)
        except Exception:
            return None
        morsel = jar.get(COOKIE_NAME)
        return morsel.value if morsel and morsel.value else None
    return None


def error_response(status: int, code: str, message: str, headers: dict[str, str] | None = None) -> JSONResponse:
    return JSONResponse({"error": code, "message": message}, status_code=status, headers=headers)


class AuthGateMiddleware:
    def __init__(self, app: ASGIApp, auth: Authenticator) -> None:
        self.app = app
        self.auth = auth

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "lifespan":
            await self.app(scope, receive, send)
            return
        if scope["type"] not in ("http", "websocket"):
            return
        ip = client_ip(dict(scope["headers"]), (scope.get("client") or ("unknown", 0))[0])
        state = scope.setdefault("state", {})
        state["ip"] = ip
        status = 500
        public_shell = scope["type"] == "http" and is_public_shell(
            self.auth.panel_dist, scope["method"], scope["path"])

        async def tracking_send(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        try:
            await self._dispatch(scope, receive, tracking_send, send, ip)
        except Exception as exc:  # fail closed, never leak details or tokens
            log.error("unhandled error: %s", type(exc).__name__)
            if scope["type"] == "http" and status == 500:
                await error_response(500, "internal_error", "Internal error")(scope, receive, send)
        finally:
            if scope["type"] == "http" and scope["path"] != "/healthz" and not public_shell:
                self.auth.audit.record(state.get("device"), scope["method"], scope["path"], status, ip)

    async def _dispatch(self, scope: Scope, receive: Receive, tsend: Send, raw_send: Send, ip: str) -> None:
        auth = self.auth
        state = scope["state"]
        if scope["type"] == "websocket":
            entry = auth.identify(extract_token(scope)) if not auth.limiter.retry_after(ip) else None
            if entry is None:
                await raw_send({"type": "websocket.close", "code": 1008})
                return
            state.update(device=entry.device, scope=entry.scope)
            await self.app(scope, receive, raw_send)
            return
        method = scope["method"]
        open_route = (method, scope["path"]) in OPEN_ROUTES
        if (open_route and scope["path"] == "/healthz") or is_public_shell(
                auth.panel_dist, method, scope["path"]):
            await self.app(scope, receive, tsend)  # public: no limiter, no audit, no token check
            return
        wait = auth.limiter.retry_after(ip)
        if wait:
            resp = error_response(429, "too_many_attempts", "Too many failed attempts", {"Retry-After": str(wait)})
            await resp(scope, receive, tsend)
            return
        if method in STATE_CHANGING and not origin_allowed(dict(scope["headers"]), auth.origin):
            await error_response(403, "bad_origin", "Origin not allowed")(scope, receive, tsend)
            return
        if open_route:  # login routes validate the credential themselves
            await self.app(scope, receive, tsend)
            return
        token = extract_token(scope)
        entry = auth.identify(token)
        if entry is None:
            if token:
                auth.limiter.record_failure(ip)
            await error_response(401, UNAUTHORIZED["error"], UNAUTHORIZED["message"])(scope, receive, tsend)
            return
        state.update(device=entry.device, scope=entry.scope)
        await self.app(scope, receive, tsend)


def require_write(request: Request) -> None:
    """Dependency: 403 unless the authenticated token has write scope."""
    if request.scope.get("state", {}).get("scope") != "write":
        raise HTTPException(status_code=403, detail="write scope required")


def forbid_read_scope_on_task(request: Request, thread: dict) -> None:
    """Task threads are write-only: a read token may not touch them."""
    if thread.get("mode") == "task":
        require_write(request)
