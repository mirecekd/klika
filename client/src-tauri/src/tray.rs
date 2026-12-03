// client/src-tauri/src/tray.rs
//! Tray icon and menu: Open, Set token, Start with Windows (off by default), Quit.

use tauri::menu::{CheckMenuItem, Menu, MenuItem, PredefinedMenuItem};
use tauri::tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent};
use tauri::{AppHandle, Manager};
use tauri_plugin_autostart::ManagerExt;

use crate::hook::{self, Trigger};
use crate::window;

pub fn build(app: &AppHandle) -> tauri::Result<()> {
    let autostart_on = app.autolaunch().is_enabled().unwrap_or(false);
    let open = MenuItem::with_id(app, "open", "Open", true, None::<&str>)?;
    let token = MenuItem::with_id(app, "token", "Set token", true, None::<&str>)?;
    let autostart = CheckMenuItem::with_id(app, "autostart", "Start with Windows", true, autostart_on, None::<&str>)?;
    let quit = MenuItem::with_id(app, "quit", "Quit", true, None::<&str>)?;
    let menu = Menu::with_items(app, &[&open, &token, &autostart, &PredefinedMenuItem::separator(app)?, &quit])?;

    let icon = app.default_window_icon().cloned().ok_or(tauri::Error::WindowNotFound)?;
    TrayIconBuilder::new()
        .icon(icon)
        .tooltip("KLIKA")
        .menu(&menu)
        .show_menu_on_left_click(false)
        .on_menu_event(move |app, event| match event.id().as_ref() {
            "open" => {
                let _ = hook::post(Trigger::Open);
            }
            "token" => {
                let handle = app.clone();
                std::thread::spawn(move || window::show_token_page(&handle));
            }
            "autostart" => {
                let launch = app.autolaunch();
                let result = if autostart.is_checked().unwrap_or(false) { launch.enable() } else { launch.disable() };
                if result.is_err() {
                    let _ = autostart.set_checked(launch.is_enabled().unwrap_or(false));
                }
            }
            "quit" => app.exit(0),
            _ => {}
        })
        .on_tray_icon_event(|tray, event| {
            if let TrayIconEvent::Click { button: MouseButton::Left, button_state: MouseButtonState::Up, .. } = event {
                let _ = tray.app_handle().state::<window::Panel>();
                let _ = hook::post(Trigger::Open);
            }
        })
        .build(app)?;
    Ok(())
}
