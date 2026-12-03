# client/README.md

# KLIKA Windows client

Tray app (Tauri 2) that opens the KLIKA panel in a small frameless window next to the mouse
cursor. It copies the current selection from the foreground app and passes it to the panel as
`?text=`. The panel is the same web page as the PWA; the client adds no logic of its own.

Layout: `core/` pure logic (URLs, origin lock, window placement, token check; tested on any OS),
`src-tauri/` the Windows app (hook, clipboard capture, window, tray, token storage), `ui/` the
local token page.

## Build

On Windows with Rust and the WebView2 runtime (included in Windows 10/11):

    cd client
    cargo test                       # pure logic
    cargo install tauri-cli --version "^2" --locked
    cd src-tauri
    cargo tauri build                # installer in client/target/release/bundle/nsis/

CI: `.github/workflows/release.yml` builds the installer on every release and attaches it to the
GitHub Release. The server URL is compiled in from `KLIKA_DEFAULT_URL` (the repository variable
`KLIKA_URL`; empty means none):

    KLIKA_DEFAULT_URL=https://klika.example.org cargo tauri build

## First run

1. Start KLIKA. With no token stored a small window asks for it. When no server URL is known
   (see below) the window asks for the URL as well; only https is accepted.
2. Paste the value of `TOKEN_WINDOWS` from the server `.env` and press Save.
3. The token goes to Windows Credential Manager (entry `KLIKA`). It is never written to a file
   and never logged. Once per app start the client opens `<base>/login?t=<token>` so the server
   sets its cookie; every other URL carries no token.
4. "Set token" in the tray menu replaces it.

Server URL, first match wins:

1. environment variable `KLIKA_URL`;
2. `%APPDATA%\org.klika.client\config.json` containing `{"url": "https://..."}`;
3. the URL compiled in from `KLIKA_DEFAULT_URL` at build time (none when unset or empty).

When none is known, the token page asks for the URL (https only, validated by the core helper) and
saves it to that `config.json`. Plain http is accepted only from the three sources above for
localhost, never from the token page. The token itself is never written to the config file.

## Hotkeys

- `Win+Y` (swallowed by a low-level keyboard hook; Windows reserves it)
- `Ctrl+Alt+Y` (fallback, same hook)
- mouse side button `XButton1` (back button; swallowed, so it no longer navigates back)
- `Esc` hides the panel; it also hides when it loses focus.

Tray menu: Open, Set token, Start with Windows (off by default), Quit.

## Known limits

- Not tested on a real Windows host. It was only type-checked on Linux for the
  `x86_64-pc-windows-gnu` target.
- Win+Y is reserved by Windows, so the hook swallows it. Security software may flag a global
  keyboard hook. Plain Win and all other keys pass through; a hidden key press is injected after
  Win+Y so the Start menu does not open.
- The hook does not receive keys typed into elevated (administrator) windows unless KLIKA runs
  elevated too.
- Selection capture uses Ctrl+C and restores only the previous clipboard text; other clipboard
  formats (images, files) are lost. Apps that ignore Ctrl+C give no selection.
- The panel is not shown over exclusive full-screen apps.

## If the exe is blocked (managed PCs)

On managed Windows PCs the Defender attack surface reduction (ASR) rule "Block executable files
from running unless they meet a prevalence, age, or trusted list criterion" blocks every new
unsigned `.exe`, including the KLIKA installer and build scripts that produce one. The correct
fixes are:

- (a) ask the administrator for an exclusion for the exact path of the KLIKA exe;
- (b) use the AutoHotkey script `client/ahk/klika.ahk`, which runs inside the already installed
  AutoHotkey and needs no new exe.

Script setup:

1. Install AutoHotkey v2 from autohotkey.com, or `winget install AutoHotkey.AutoHotkey`.
2. Copy `klika.ini.example` to `klika.ini` (same folder as `klika.ahk`) and set `url=` to your
   https server address.
3. Double-click `klika.ahk`. A tray icon appears; "Start with Windows" there is off by default.
4. Press `Win+Y` (or `Ctrl+Alt+Y`, or the mouse side button). In the panel type the device token
   once. The script never handles the token; the login cookie stays in the dedicated Edge
   profile `%APPDATA%\klika-edge`, so later starts are already signed in.

The script opens the panel in an Edge app-mode window near the cursor with the current selection
as `?text=` (capped at 3000 characters). Known differences from the native client: it is a normal
window, so `Esc` and losing focus do not hide it (the previous panel window is closed when a new
one opens); the clipboard is restored after capture.

The script is untested on a real Windows host. Assumptions: Microsoft Edge is installed (found
under Program Files, else `msedge` on PATH), AutoHotkey v2 is installed, the panel page title
starts with `KLIKA`, and the server URL is https.
