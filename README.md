<img src="https://capsule-render.vercel.app/api?type=waving&height=200&color=0:202323,55:303635,100:e7ac80&text=KLIKA&fontColor=f1d6b4&fontSize=58&fontAlignY=38&desc=One%20handle%20to%20your%20assistant%20from%20every%20device&descSize=20&descColor=f1d6b4&descAlignY=60" width="100%" alt="" />

<div align="center">

![Python](https://img.shields.io/badge/Python-3.12-blue?style=for-the-badge&logo=python&logoColor=e7ac80&color=e7ac80&labelColor=303635)
![FastAPI](https://img.shields.io/badge/FastAPI-API-green?style=for-the-badge&logo=fastapi&logoColor=e7ac80&color=e7ac80&labelColor=303635)
![TypeScript](https://img.shields.io/badge/TypeScript-Panel-blue?style=for-the-badge&logo=typescript&logoColor=e7ac80&color=e7ac80&labelColor=303635)
![Rust](https://img.shields.io/badge/Rust-Client-orange?style=for-the-badge&logo=rust&logoColor=e7ac80&color=e7ac80&labelColor=303635)
![Docker](https://img.shields.io/badge/Docker-Container-blue?style=for-the-badge&logo=docker&logoColor=e7ac80&color=e7ac80&labelColor=303635)
![License MIT](https://img.shields.io/badge/License-MIT-green?style=for-the-badge&logo=opensourceinitiative&logoColor=e7ac80&color=e7ac80&labelColor=303635)
[![TESTS](https://img.shields.io/github/actions/workflow/status/mirecekd/klika/tests.yml?branch=main&style=for-the-badge&label=TESTS&logo=githubactions&logoColor=e7ac80&color=e7ac80&labelColor=303635)](https://github.com/mirecekd/klika/actions/workflows/tests.yml)
[![RELEASE](https://img.shields.io/github/v/release/mirecekd/klika?style=for-the-badge&label=RELEASE&logo=github&logoColor=e7ac80&color=e7ac80&labelColor=303635)](https://github.com/mirecekd/klika/releases)

</div>

<div align="center">

[![Buy Me a Beer](https://img.shields.io/badge/Buy%20Me%20a%20Beer-FFDD00?style=for-the-badge&logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/mirecekd) If you like my work you can Buy Me a Beer or send me a tip via [![PayPal](https://img.shields.io/badge/PayPal-00457C?style=for-the-badge&logo=paypal&logoColor=white)](https://www.paypal.me/mirecekd)

</div>

## 🚀 What is KLIKA?

KLIKA gives you one handle to your personal AI assistant from every device. You run one small
server. Your phone, tablet, browser and Windows PC all open the same web panel, so a question
you start on one device is a thread you can continue on another.

- **Query mode** asks questions and gets streamed answers.
- **Task mode** lets the assistant work in one of your project directories. It needs a device
  token with write scope and asks for confirmation before it acts.
- On Windows, a tray client opens the panel next to the mouse cursor and passes the text you
  selected in any app (`Win+Y`, `Ctrl+Alt+Y` or a mouse side button).

> **Honest status.** KLIKA is early. Most of the plumbing is real: authentication, scopes,
> threads, streaming, the panel, the container and the release pipeline. The assistant engines
> are not wired yet:
>
> - the `pi` and `hermes` engines answer `501 not_implemented`;
> - the `fast` engine is a stub that echoes your text back;
> - `/v1/remember` and the Task mode confirmation also answer `501` for now.
>
> The Windows client has **not been tested on a real Windows host**. It is built by CI and was
> only type-checked on Linux. Expect rough edges.

## 🧠 How it works?

### 1. One server holds everything

A single FastAPI process serves the built web panel and the JSON/SSE API under `/v1`. Threads,
files and the audit log live in one data directory (`/data` in the container).

### 2. Every device gets its own token

You define one long random token per device (`TOKEN_PHONE`, `TOKEN_WINDOWS`, ...) and a scope
for it: `read` or `write`. The server checks the token and the scope on every request. A
device that is lost is cut off by deleting its token and restarting the server.

### 3. The panel is the same everywhere

Phones and browsers open the panel at your public URL and log in once with `/login?t=<token>`.
The server answers with an HttpOnly cookie and from then on the token is not in any URL.

### 4. The Windows client is a thin shell

The tray app copies the current selection, opens the same panel in a small frameless window
next to the cursor and passes the text as `?text=`. It stores its token in Windows Credential
Manager and adds no logic of its own.

### 5. Engines answer

A thread names an engine (`fast`, `pi`, `hermes`) and a mode (`query`, `task`). The server
streams the answer to the panel as server-sent events. See [docs/api-contract.md](docs/api-contract.md).

## ✨ Features

- One panel for phone, tablet, browser and Windows; installable as a PWA.
- Per-device tokens with `read` / `write` scope, enforced on the server.
- Streaming answers (SSE), threads, file upload (up to 50 MB) and project picker.
- Fail-closed gate: no valid token means no data, only the static shell is public.
- Brute-force limiter, Origin check, HttpOnly cookies and strict security headers.
- Windows tray client with global hotkeys and selection capture.
- Multi-arch container image (`linux/amd64`, `linux/arm64`) with a read-only root filesystem.
- Date-based versions, one release per merge to `main`.

## 🛠️ Technology Stack

| Part | Technology |
|---|---|
| Server | Python 3.12, FastAPI, Uvicorn |
| Panel | TypeScript, Vite, Vitest (plain SPA, no framework runtime, no external hosts) |
| Windows client | Rust, Tauri 2, WebView2, Windows Credential Manager |
| Packaging | Docker (multi-arch), NSIS installer |
| CI/CD | GitHub Actions, GitHub Container Registry |

## 🏗️ Architecture

```mermaid
flowchart LR
    phone[Phone / tablet PWA] -->|HTTPS + cookie| proxy
    browser[Browser] -->|HTTPS + cookie| proxy
    win[Windows tray client] -->|HTTPS + cookie| proxy
    proxy[Reverse proxy<br/>TLS only] --> server
    subgraph server[KLIKA server]
        gate[Auth gate<br/>token + scope] --> api[API /v1 + SSE]
        gate --> shell[Static panel shell]
        api --> data[(Data dir<br/>threads, files, audit)]
        api --> engines[Engines<br/>fast, pi, hermes]
    end
```

```text
 devices ──HTTPS──> reverse proxy (TLS) ──> KLIKA server :8690
                                              ├─ auth gate (fail closed)
                                              ├─ panel shell (static)
                                              ├─ /v1 API + SSE ──> engines
                                              └─ /data (threads, files, audit)
```

The reverse proxy only terminates TLS and forwards `X-Forwarded-*`. It does not authenticate:
the KLIKA server is the only gate.

## 📦 Get the image

Server (container, `linux/amd64` and `linux/arm64`):

```bash
docker run -d --name klika --restart unless-stopped \
  -p 127.0.0.1:8690:8690 \
  -e TOKEN_PHONE="$(openssl rand -base64 48)" -e TOKEN_PHONE_SCOPE=write \
  -v "$PWD/data:/data" \
  ghcr.io/mirecekd/klika:latest
```

Note down the token you generated; it is the only place it appears. For anything longer than a
test use [docker-compose.example.yml](docker-compose.example.yml): copy it to
`docker-compose.yml`, put the `TOKEN_*` lines into `./.env`, and run `docker compose up -d`.
Put a TLS reverse proxy in front and open `https://klika.example.org/login?t=<token>` once per
device.

Windows client: download `klika-client-<version>-setup.exe` from the
[Releases page](https://github.com/mirecekd/klika/releases). The installer is unsigned, so
Windows SmartScreen will warn you.

## 🔧 Configuration

Server settings (environment variables, or a `.env` file; `KLIKA_ENV_FILE` points at another
file):

| Setting | Default | Meaning |
|---|---|---|
| `TOKEN_<DEVICE>` | none (required) | Token of one device, at least 32 characters. At least one token is needed, the server refuses to start without valid tokens. Tokens must be unique. |
| `TOKEN_<DEVICE>_SCOPE` | none | `read` or `write`. `read` cannot use Task mode, `/v1/remember` or upload to a Task thread; wrong scope gets `403`. |
| `KLIKA_HOST` | `127.0.0.1` (`0.0.0.0` in the container) | Address to bind. |
| `KLIKA_PORT` | `8690` | Port to bind. |
| `KLIKA_DATA_DIR` | `./data` (`/data` in the container) | Threads, files and the audit log. |
| `KLIKA_ORIGIN` | unset | Your public origin, e.g. `https://klika.example.org`. State-changing requests must carry no `Origin` or exactly this one. When unset, the Origin must match the request host. |
| `KLIKA_AGENTMEMORY_URL` | `http://127.0.0.1:3111` | URL of the optional memory service. |
| `KLIKA_FORWARDED_ALLOW_IPS` | `127.0.0.1` in the container | Proxy addresses whose `X-Forwarded-*` headers are trusted (client IP for the limiter). Set it when the proxy reaches the container from another address. |
| `KLIKA_PANEL_DIST` | `panel/dist` (`/app/panel/dist` in the container) | Where the built panel is served from. |
| `KLIKA_ENV_FILE` | `.env` | Path of an env file to read. |
| `KLIKA_AGENTMEMORY_ENV` | unset | Env file for the memory service. |
| `KLIKA_TASK_EXCLUDE` | the home directory of the server user | Directory kept out of the Task mode project list. |

Windows client:

| Setting | Meaning |
|---|---|
| `KLIKA_DEFAULT_URL` | Build time only. Server URL compiled into the exe. CI takes it from the repository variable `KLIKA_URL`; empty means none. |
| `KLIKA_URL` | Environment variable at run time, overrides the config file and the compiled default. |
| `config.json` | `%APPDATA%\org.klika.client\config.json` with `{"url": "https://..."}`. |
| Token page | Asks for the device token, and for the server URL when none is known (https only). The URL is saved to `config.json`, the token goes to Windows Credential Manager and never to a file. |

More in [client/README.md](client/README.md).

## 🔒 Security

- **Device tokens**: one per device, at least 32 characters, compared in constant time.
  Use `openssl rand -base64 48`.
- **Fail closed**: every route except `/healthz` and the static shell needs a valid token.
  If tokens are missing or invalid the server does not start.
- **Only the static shell is public**: the panel files hold no data and no secrets.
- **Brute-force limiter**: per client IP, 10 failed attempts in 10 minutes give `429` for
  15 minutes.
- **Origin check** on every state-changing request, plus strict security headers.
- **HttpOnly cookies**: after `/login?t=<token>` the token is not in the URL, scripts cannot
  read the cookie.
- **Scope on the server**: `read` and `write` are checked by the API, never by the UI.
- **TLS** comes from your reverse proxy. Never expose the plain port to the internet.

Do **not** put the panel on the open internet unless every token is long and random. Task mode
with a `write` token is effectively **a shell on your server**: it lets the assistant read and
change files in your project directories. Give `write` only to devices you trust and mount only
the directories that you want to expose.

## 🧭 Versioning and releases

Versions look like `YYYYMMDD.X`: the build day and a counter of that day (`20261203.1`,
`20261203.2`, ...). Every push to `main` runs the tests, and when they pass the release
workflow:

1. computes the next version from the existing git tags (no bump commit is pushed);
2. creates the tag and the GitHub Release with generated notes;
3. builds and pushes `ghcr.io/mirecekd/klika:<version>` and `:latest` (amd64 and arm64);
4. builds the Windows installer and attaches `klika-client-<version>-setup.exe` to the release.

The Windows installer metadata uses `YYYY.MMDD.X` (for `20261203.1`: `2026.1203.1`) because
Windows version fields hold 16-bit numbers. The file name and the release keep the full version.
The Windows build needs the repository variable `KLIKA_URL` if the exe should know your server.

## 🧪 Development

```bash
# privacy check of the tree
python3 scripts/privacy_scan.py --tree

# server (Python 3.12)
cd server && python -m pip install -e . pytest httpx && pytest -q

# panel (Node 22)
cd panel && npm ci && npm test && npm run build

# Windows client, pure logic (runs on any OS)
cd client && cargo test --locked
```

Layout: `server/` API, `panel/` web panel, `client/` Windows tray app, `docs/` API contract,
`scripts/` release and privacy tooling. Install the git hooks with `scripts/install-hooks.sh`.

## ☕ Support

<div align="center">

[![Buy Me A Coffee](https://www.buymeacoffee.com/assets/img/custom_images/orange_img.png)](https://www.buymeacoffee.com/mirecekd) [![PayPal.me](https://www.paypalobjects.com/en_US/i/btn/btn_donateCC_LG.gif)](https://www.paypal.com/donate/?business=LJ5ZF7Q9KMTRW&no_recurring=0&currency_code=USD)

</div>

## 📄 License

MIT License - see the `LICENSE` file for details.

## 👤 Author

Miroslav Dvorak - mirecekd@gmail.com

<img src="https://capsule-render.vercel.app/api?type=waving&height=110&section=footer&color=0:e7ac80,55:303635,100:202323" width="100%" alt="" />
