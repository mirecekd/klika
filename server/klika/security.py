# server/klika/security.py
"""Security headers on every response, including error responses from the gate."""
from __future__ import annotations

from urllib.parse import urlsplit

from starlette.types import ASGIApp, Message, Receive, Scope, Send

SECURITY_HEADERS = {
    b"x-content-type-options": b"nosniff",
    b"x-frame-options": b"DENY",
    b"referrer-policy": b"no-referrer",
    b"content-security-policy": (
        b"default-src 'self'; img-src 'self' data: blob:; connect-src 'self'; frame-ancestors 'none'"
    ),
}


class SecurityHeadersMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                kept = [(k, v) for k, v in message.get("headers", []) if k.lower() not in SECURITY_HEADERS]
                message["headers"] = kept + list(SECURITY_HEADERS.items())
            await send(message)

        await self.app(scope, receive, send_with_headers)


def origin_allowed(headers: dict[bytes, bytes], configured: str | None) -> bool:
    """Origin check for state-changing requests; a missing Origin header is allowed.

    With KLIKA_ORIGIN set the Origin must equal it. Otherwise its host must equal the
    request host: the last X-Forwarded-Host entry (set by the reverse proxy) or the Host header.
    Anything unparsable or mismatching is rejected.
    """
    raw = headers.get(b"origin")
    if raw is None:
        return True
    origin = raw.decode("latin-1")
    if configured:
        return origin == configured
    forwarded = headers.get(b"x-forwarded-host", b"").decode("latin-1").split(",")[-1].strip()
    host = (forwarded or headers.get(b"host", b"").decode("latin-1")).strip().lower()
    try:
        origin_host = urlsplit(origin).netloc.lower()
    except ValueError:
        return False
    return bool(host) and origin_host == host
