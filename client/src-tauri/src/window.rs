// client/src-tauri/src/window.rs
//! The panel window (frameless, always on top, hidden until a trigger) and the local token window.
//! The token goes only into `<base>/login?t=`, once per app start; every other URL is token-free.

use std::sync::{Mutex, RwLock};
use std::time::{Duration, Instant};
use tauri::webview::{NewWindowResponse, PageLoadEvent};
use tauri::{
    AppHandle, Manager, PhysicalPosition, PhysicalSize, Url, WebviewUrl, WebviewWindow,
    WebviewWindowBuilder, WindowEvent,
};

use klika_core::geometry::{place_near_cursor, Rect};
use klika_core::urls::{is_allowed_origin, is_local_page, login_url, panel_url, token_page_query};

use crate::token;

const MAIN: &str = "main";
const TOKEN: &str = "token";
const PANEL_SIZE: (f64, f64) = (420.0, 640.0);
/// Focus-loss events right after showing are noise from the focus handover.
const FOCUS_GRACE: Duration = Duration::from_millis(400);

#[derive(PartialEq)]
enum Phase {
    /// No successful login in this app run.
    Idle,
    /// `/login?t=` was requested, waiting for its redirect to finish.
    LoggingIn,
    LoggedIn,
}

struct State {
    phase: Phase,
    /// URL to open when the login finishes.
    pending: Option<Url>,
    shown_at: Option<Instant>,
}

pub struct Panel {
    /// `None` until the server URL is known (build default, config file, or the token page).
    base: RwLock<Option<Url>>,
    state: Mutex<State>,
}

impl Panel {
    pub fn new(base: Option<Url>) -> Panel {
        Panel {
            base: RwLock::new(base),
            state: Mutex::new(State { phase: Phase::Idle, pending: None, shown_at: None }),
        }
    }

    fn base(&self) -> Option<Url> {
        self.base.read().unwrap().clone()
    }

    pub fn has_base(&self) -> bool {
        self.base.read().unwrap().is_some()
    }

    pub fn set_base(&self, base: Url) {
        *self.base.write().unwrap() = Some(base);
    }
}

fn panel(app: &AppHandle) -> tauri::State<'_, Panel> {
    app.state::<Panel>()
}

/// The stored token and the server URL, or `None` while either is still missing.
fn credentials(app: &AppHandle) -> Option<(String, Url)> {
    Some((token::load()?, panel(app).base()?))
}

/// First run: no token or server URL yet, so ask for them. Otherwise log in with a hidden panel window.
pub fn start(app: &AppHandle) {
    match credentials(app) {
        None => show_token_page(app),
        Some((t, base)) => {
            let url = login_target(app, &t, &base, panel_url(&base, None));
            let _ = load(app, &url);
        }
    }
}

/// What to load for `target`: the target itself once logged in, otherwise the login URL
/// (the target opens after the login finished).
fn login_target(app: &AppHandle, token: &str, base: &Url, target: Url) -> Url {
    let p = panel(app);
    let mut st = p.state.lock().unwrap();
    match st.phase {
        Phase::LoggedIn => target,
        Phase::LoggingIn => {
            st.pending = Some(target);
            // The login request is already running; keep the window on it.
            login_url(base, token)
        }
        Phase::Idle => {
            st.phase = Phase::LoggingIn;
            st.pending = Some(target);
            login_url(base, token)
        }
    }
}

/// Navigates the main window to `url`, creating it (hidden) on first use.
fn load(app: &AppHandle, url: &Url) -> tauri::Result<WebviewWindow> {
    if let Some(win) = app.get_webview_window(MAIN) {
        win.navigate(url.clone())?;
        return Ok(win);
    }
    let origin_app = app.clone();
    let win = WebviewWindowBuilder::new(app, MAIN, WebviewUrl::External(url.clone()))
        .title("KLIKA")
        .inner_size(PANEL_SIZE.0, PANEL_SIZE.1)
        .decorations(false)
        .resizable(false)
        .always_on_top(true)
        .skip_taskbar(true)
        .visible(false)
        .devtools(cfg!(debug_assertions))
        .on_navigation(move |url| {
            panel(&origin_app).base().is_some_and(|base| is_allowed_origin(&base, url)) || is_local_page(url)
        })
        .on_new_window(|_, _| NewWindowResponse::Deny)
        .on_page_load(|win, payload| {
            if payload.event() == PageLoadEvent::Finished {
                login_finished(win.app_handle(), payload.url());
            }
        })
        .build()?;
    let (w, handle) = (win.clone(), app.clone());
    win.on_window_event(move |event| match event {
        WindowEvent::CloseRequested { api, .. } => {
            api.prevent_close();
            let _ = w.hide();
        }
        WindowEvent::Focused(false) => {
            let recent = panel(&handle).state.lock().unwrap().shown_at.is_some_and(|t| t.elapsed() < FOCUS_GRACE);
            if !recent {
                let _ = w.hide();
            }
        }
        _ => {}
    });
    Ok(win)
}

/// Runs after every page load of the panel window; only matters while logging in.
fn login_finished(app: &AppHandle, url: &Url) {
    let p = panel(app);
    let mut st = p.state.lock().unwrap();
    if st.phase != Phase::LoggingIn {
        return;
    }
    let pending = st.pending.take();
    // Success redirects (303) to "/"; still being on /login means the server refused or was unreachable.
    if url.path() == "/login" {
        st.phase = Phase::Idle;
        drop(st);
        hide(app);
        show_token_page_with(Some("login"), app);
    } else {
        st.phase = Phase::LoggedIn;
        drop(st);
        if let Some(tw) = app.get_webview_window(TOKEN) {
            let _ = tw.close();
        }
        if let (Some(target), Some(win)) = (pending, app.get_webview_window(MAIN)) {
            if target != *url {
                let _ = win.navigate(target);
            }
        }
    }
}

/// Opens the panel at the cursor, with the selection in the URL when there is one.
pub fn show_at_cursor(app: &AppHandle, selection: Option<String>) {
    let Some((t, base)) = credentials(app) else { return show_token_page(app) };
    let target = panel_url(&base, selection.as_deref());
    let url = login_target(app, &t, &base, target);
    if let Ok(win) = load(app, &url) {
        place_and_show(app, &win);
    }
}

fn place_and_show(app: &AppHandle, win: &WebviewWindow) {
    let cursor = app.cursor_position().unwrap_or(PhysicalPosition::new(0.0, 0.0));
    let monitor = app
        .monitor_from_point(cursor.x, cursor.y)
        .ok()
        .flatten()
        .or_else(|| app.primary_monitor().ok().flatten());
    if let Some(m) = monitor {
        let scale = m.scale_factor();
        let size = ((PANEL_SIZE.0 * scale).round() as i32, (PANEL_SIZE.1 * scale).round() as i32);
        let wa = m.work_area();
        let work = Rect { x: wa.position.x, y: wa.position.y, width: wa.size.width as i32, height: wa.size.height as i32 };
        let (x, y) = place_near_cursor((cursor.x as i32, cursor.y as i32), size, work);
        let _ = win.set_size(PhysicalSize::new(size.0 as u32, size.1 as u32));
        let _ = win.set_position(PhysicalPosition::new(x, y));
    }
    panel(app).state.lock().unwrap().shown_at = Some(Instant::now());
    let _ = win.show();
    let _ = win.set_focus();
}

pub fn hide(app: &AppHandle) {
    if let Some(win) = app.get_webview_window(MAIN) {
        let _ = win.hide();
    }
}

/// Called by the token page after the token (and the server URL, if it was asked for) was stored:
/// log in with it and open the panel.
pub fn login_and_show(app: &AppHandle, token: &str) {
    let Some(base) = panel(app).base() else { return show_token_page(app) };
    panel(app).state.lock().unwrap().phase = Phase::Idle;
    let url = login_target(app, token, &base, panel_url(&base, None));
    if let Ok(win) = load(app, &url) {
        place_and_show(app, &win);
    }
}

pub fn show_token_page(app: &AppHandle) {
    show_token_page_with(None, app);
}

/// `msg` is a hint key understood by ui/token.js (`login`). The page also asks for the server URL
/// while it is unknown, and after a failed login (prefilled, so a typo can be fixed).
fn show_token_page_with(msg: Option<&str>, app: &AppHandle) {
    let base = panel(app).base();
    let url_hint = match (&base, msg) {
        (None, _) => Some(String::new()),
        (Some(b), Some("login")) => Some(b.as_str().to_string()),
        _ => None,
    };
    let query = token_page_query(msg, url_hint.as_deref());
    if let Some(win) = app.get_webview_window(TOKEN) {
        if let Ok(mut url) = win.url() {
            if url.query().unwrap_or("") != query {
                url.set_query(if query.is_empty() { None } else { Some(&query) });
                let _ = win.navigate(url);
            }
        }
        let _ = win.show();
        let _ = win.set_focus();
        return;
    }
    let path = if query.is_empty() { "token.html".to_string() } else { format!("token.html?{query}") };
    let _ = WebviewWindowBuilder::new(app, TOKEN, WebviewUrl::App(path.into()))
        .title("KLIKA token")
        .inner_size(420.0, 300.0)
        .resizable(false)
        .always_on_top(true)
        .center()
        .devtools(cfg!(debug_assertions))
        .on_navigation(is_local_page)
        .on_new_window(|_, _| NewWindowResponse::Deny)
        .build();
}
