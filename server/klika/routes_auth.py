# server/klika/routes_auth.py
"""Login, logout and identity routes."""
from __future__ import annotations

import json
from urllib.parse import parse_qs

from fastapi import APIRouter, Request, Response
from starlette.responses import JSONResponse, RedirectResponse

from .auth import COOKIE_NAME, UNAUTHORIZED, Authenticator

router = APIRouter()
COOKIE_MAX_AGE = 31536000
MAX_LOGIN_BODY = 4096


def _unauthorized() -> JSONResponse:
    return JSONResponse(UNAUTHORIZED, status_code=401, headers={"Cache-Control": "no-store"})


def _set_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        COOKIE_NAME, token, max_age=COOKIE_MAX_AGE, path="/", secure=True, httponly=True, samesite="strict"
    )


async def _read_limited(request: Request) -> bytes:
    body = b""
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_LOGIN_BODY:
            return b""
    return body


def _auth(request: Request) -> Authenticator:
    return request.app.state.auth


@router.post("/v1/login")
async def login(request: Request) -> Response:
    auth = _auth(request)
    token = None
    try:
        data = json.loads(await _read_limited(request) or b"null")
        token = data.get("token") if isinstance(data, dict) else None
    except ValueError:
        pass
    entry = auth.identify(token if isinstance(token, str) else None)
    if entry is None or not isinstance(token, str):
        auth.limiter.record_failure(request.scope["state"]["ip"])
        return _unauthorized()
    request.scope["state"]["device"] = entry.device
    response = Response(status_code=204, headers={"Cache-Control": "no-store"})
    _set_cookie(response, token)
    return response


@router.get("/login")
async def login_link(request: Request) -> Response:
    auth = _auth(request)
    values = parse_qs(request.scope["query_string"].decode("latin-1")).get("t", [])
    token = values[0] if len(values) == 1 else None
    entry = auth.identify(token)
    if entry is None or token is None:
        if token:
            auth.limiter.record_failure(request.scope["state"]["ip"])
        return _unauthorized()
    request.scope["state"]["device"] = entry.device
    response = RedirectResponse("/", status_code=303)
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cache-Control"] = "no-store"
    _set_cookie(response, token)
    return response


@router.post("/v1/logout")
async def logout() -> Response:
    response = Response(status_code=204)
    response.delete_cookie(COOKIE_NAME, path="/", secure=True, httponly=True, samesite="strict")
    return response


@router.get("/v1/me")
async def me(request: Request) -> dict[str, str]:
    state = request.scope["state"]
    return {"device": state["device"], "scope": state["scope"]}
