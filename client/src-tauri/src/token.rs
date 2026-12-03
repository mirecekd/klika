// client/src-tauri/src/token.rs
//! Device token in Windows Credential Manager. Never written to a file or the registry, never logged.

use keyring::Entry;
use tauri::{AppHandle, Manager};

const SERVICE: &str = "KLIKA";
const ACCOUNT: &str = "windows-device-token";

fn entry() -> Result<Entry, String> {
    Entry::new(SERVICE, ACCOUNT).map_err(|_| "Credential Manager is not available.".to_string())
}

/// `None` when no token is stored (first run) or the store cannot be read.
pub fn load() -> Option<String> {
    entry().ok()?.get_password().ok().filter(|t| !t.is_empty())
}

fn store(token: &str) -> Result<(), String> {
    entry()?.set_password(token).map_err(|_| "Could not store the token in Credential Manager.".to_string())
}

/// Called by the local token page only (see capabilities/token.json). `url` is sent when the page
/// asked for the server URL; it is validated by the core helper (https only) and saved to config.json.
#[tauri::command]
pub async fn set_token(app: AppHandle, token: String, url: Option<String>) -> Result<(), String> {
    let token = klika_core::token_check::validate(&token)?;
    let new_base = match url.as_deref().map(str::trim).filter(|u| !u.is_empty()) {
        Some(raw) => Some(klika_core::config::parse_user_url(raw)?),
        None => None,
    };
    let panel = app.state::<crate::window::Panel>();
    if new_base.is_none() && !panel.has_base() {
        return Err("Enter the server URL.".to_string());
    }
    store(&token)?;
    if let Some(base) = new_base {
        crate::app::save_base(&app, &base)?;
        panel.set_base(base);
    }
    crate::window::login_and_show(&app, &token);
    Ok(())
}
