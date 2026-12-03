# KLIKA API contract (v0, 2026-12-03)

This is the interface between `server/` (FastAPI) and `panel/` (Vite + TypeScript).
Server owns the API, panel owns the UI. Neither side may change this file; report the
need for a change to the parent instead.

Server listens on `127.0.0.1:8690`. A reverse proxy terminates TLS for `klika.example.org`
and does NOT authenticate. The server is the only gate and fails closed.

## Auth (step 0, built first)

- Tokens live in `.env`: `TOKEN_<DEVICE>=<256-bit url-safe string>` and
  `TOKEN_<DEVICE>_SCOPE=read|write`. Device name = the part after `TOKEN_`, lower-cased.
- A token is accepted from (in this order): header `Authorization: Bearer <t>`, cookie `klika_token`.
  Never from the query string except on `GET /login?t=<t>` (see below).
- Compare with `hmac.compare_digest` over a hash of the token. No token configured at
  all -> the server refuses to start. Empty or short (< 32 chars) token -> refuses to start.
- Every route except `GET /healthz` and the login page requires a valid token, including
  static panel files, SSE and WebSocket. Unknown route without a token -> 401 (never 404,
  so routes cannot be enumerated).
- `POST /v1/login` body `{"token": "..."}` -> 204 and `Set-Cookie: klika_token=<t>;
  HttpOnly; Secure; SameSite=Strict; Path=/; Max-Age=31536000`. Wrong token -> 401, same
  body and timing as any other 401.
- `GET /login?t=<t>` sets the same cookie and redirects (303) to `/` (for QR or link on the phone).
  Response has `Referrer-Policy: no-referrer` and `Cache-Control: no-store`.
- `POST /v1/logout` clears the cookie.
- `GET /v1/me` -> `{"device": "phone", "scope": "write"}`.
- Scope `read` may not call anything that writes (Task mode, `/v1/remember`, file upload to a
  Task thread). Checked on the server, never by the UI. Wrong scope -> 403.
- Brute force: per client IP (use `X-Forwarded-For` from the reverse proxy, the app is only reachable
  through it), 10 failed attempts in 10 minutes -> 429 for 15 minutes. In-memory is fine.
- Security headers on every response: `X-Content-Type-Options: nosniff`,
  `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`,
  `Content-Security-Policy: default-src 'self'; img-src 'self' data: blob:; connect-src 'self'; frame-ancestors 'none'`.
- Tokens are never logged, never echoed, never in error messages. The audit log
  (`data/audit.jsonl`) records device name, time, route, outcome.
- Origin check: state-changing requests (POST/PUT/DELETE) must have no `Origin` header or
  `Origin` equal to `https://klika.example.org` (configurable `KLIKA_ORIGIN`).

## Endpoints (v0 - panel needs these)

All JSON unless stated. Errors: `{"error": "<code>", "message": "<text>"}`.

| Method and path | Purpose |
|---|---|
| `GET /healthz` | `{"ok": true, "version": "..."}`; the only open route |
| `GET /` and static files | the built panel (`panel/dist`), behind auth |
| `GET /v1/me` | see above |
| `GET /v1/projects?cursor=` | `{"items":[{"id","name","cwd","last_active","active":bool,"task_ok":bool}],"next_cursor":str or null}`, 10 per page |
| `POST /v1/threads` | body `{"engine":"fast"\|"pi"\|"hermes","mode":"query"\|"task","project_id":str or null,"selection":str or null}` -> `{"id", ...}` |
| `GET /v1/threads/{id}` | thread with messages |
| `POST /v1/threads/{id}/messages` | body `{"text": str, "file_ids": [str]}`; response is `text/event-stream` |
| `POST /v1/threads/{id}/abort` | stop the running engine |
| `POST /v1/threads/{id}/files` | multipart upload -> `{"file_id","name","size","mime"}` (max 50 MB) |
| `POST /v1/remember` | body `{"text": str, "project_id": str or null}` -> 204 (write scope) |

SSE events of `/messages` (each `event: <name>` + `data: <json>`):

- `delta` `{"text": "..."}` - streamed answer chunk
- `tool` `{"name": "...", "status": "start"|"end"}`
- `confirm` `{"id": "...", "summary": "..."}` - Task mode: preview that needs `POST /v1/threads/{id}/confirm {"id","approve":bool}`
- `error` `{"error","message"}`
- `done` `{}`

Engines `pi` and `hermes` may answer `501 not_implemented` in v0; `fast` may be a stub that
echoes. Wiring the real engines is a later step.

## Static panel

The panel is a plain SPA built to `panel/dist` and served by the server. It uses relative
URLs only, no external hosts, no inline scripts (CSP), no emoji, Czech UI text, English code.
