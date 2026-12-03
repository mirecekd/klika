// client/src-tauri/src/app.rs
//! Wiring: single instance, config, hook thread, trigger worker, tray.

use std::sync::mpsc;
use tauri::{AppHandle, Manager};
use tauri_plugin_autostart::MacosLauncher;

use crate::hook::Trigger;
use crate::{capture, hook, token, tray, window};

/// The user config file lives in the app config dir (`%APPDATA%\<identifier>\config.json`).
fn config_path(app: &AppHandle) -> Option<std::path::PathBuf> {
    app.path().app_config_dir().ok().map(|dir| dir.join("config.json"))
}

/// `Ok(None)` when no URL is configured anywhere; the token page then asks for it.
fn load_base(app: &AppHandle) -> Result<Option<tauri::Url>, String> {
    let env_url = std::env::var("KLIKA_URL").ok();
    let file = config_path(app).and_then(|path| std::fs::read_to_string(path).ok());
    klika_core::config::resolve_base(
        env_url.as_deref(),
        file.as_deref(),
        klika_core::config::COMPILED_DEFAULT_URL,
    )
}

/// Stores the server URL typed into the token page in config.json (other keys are kept).
pub fn save_base(app: &AppHandle, url: &tauri::Url) -> Result<(), String> {
    let path = config_path(app).ok_or("No config directory is available.")?;
    let existing = std::fs::read_to_string(&path).ok();
    let text = klika_core::config::config_json_with_url(existing.as_deref(), url)?;
    if let Some(dir) = path.parent() {
        std::fs::create_dir_all(dir).map_err(|_| "Could not create the config directory.".to_string())?;
    }
    std::fs::write(&path, text).map_err(|_| "Could not write the config file.".to_string())
}

fn show_error(text: &str) {
    use windows::core::HSTRING;
    use windows::Win32::UI::WindowsAndMessaging::{MessageBoxW, MB_ICONERROR, MB_OK};
    unsafe {
        MessageBoxW(None, &HSTRING::from(text), &HSTRING::from("KLIKA"), MB_OK | MB_ICONERROR);
    }
}

/// Serial worker: the hook thread only posts triggers, the slow work (clipboard, window) happens here.
fn run_worker(app: AppHandle, rx: mpsc::Receiver<Trigger>) {
    while let Ok(trigger) = rx.recv() {
        match trigger {
            Trigger::Escape => window::hide(&app),
            Trigger::Open => window::show_at_cursor(&app, None),
            Trigger::WinY | Trigger::CtrlAltY | Trigger::XButton1 => {
                let selection = capture::capture_selection();
                window::show_at_cursor(&app, selection);
                // Presses that arrived during the capture would only re-trigger; drop them.
                while rx.try_recv().is_ok() {}
            }
        }
    }
}

pub fn run() {
    let result = tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| {
            let _ = crate::hook::post(Trigger::Open);
            let _ = app;
        }))
        .plugin(tauri_plugin_autostart::init(MacosLauncher::LaunchAgent, None))
        .invoke_handler(tauri::generate_handler![token::set_token])
        .setup(|app| {
            let base = load_base(app.handle()).map_err(|e| {
                show_error(&e);
                e
            })?;
            app.manage(window::Panel::new(base));
            let (tx, rx) = mpsc::channel();
            if let Err(e) = hook::start(tx) {
                // The tray still works; only the hotkeys are missing.
                show_error(&format!("Hotkeys are not available: {e}"));
            }
            let handle = app.handle().clone();
            std::thread::spawn(move || run_worker(handle, rx));
            tray::build(app.handle())?;
            let handle = app.handle().clone();
            std::thread::spawn(move || window::start(&handle));
            Ok(())
        })
        .run(tauri::generate_context!());
    if let Err(e) = result {
        show_error(&format!("KLIKA failed to start: {e}"));
    }
}
