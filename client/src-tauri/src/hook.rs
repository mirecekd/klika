// client/src-tauri/src/hook.rs
//! Low-level keyboard and mouse hooks on a dedicated thread. The callbacks only post a `Trigger`
//! to the worker channel (never block). Swallows Win+Y (reserved by Windows), Ctrl+Alt+Y and the
//! mouse side button XButton1. Plain Win and every other key pass through untouched.

use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{mpsc, OnceLock};
use windows::Win32::Foundation::{HINSTANCE, LPARAM, LRESULT, WPARAM};
use windows::Win32::System::LibraryLoader::GetModuleHandleW;
use windows::Win32::UI::Input::KeyboardAndMouse::{
    VIRTUAL_KEY, VK_CONTROL, VK_ESCAPE, VK_LWIN, VK_MENU, VK_RWIN, VK_Y,
};
use windows::Win32::UI::WindowsAndMessaging::{
    CallNextHookEx, DispatchMessageW, GetMessageW, SetWindowsHookExW, TranslateMessage, HC_ACTION,
    KBDLLHOOKSTRUCT, LLKHF_INJECTED, LLMHF_INJECTED, MSG, MSLLHOOKSTRUCT, WH_KEYBOARD_LL,
    WH_MOUSE_LL, WM_KEYDOWN, WM_KEYUP, WM_SYSKEYDOWN, WM_SYSKEYUP, WM_XBUTTONDOWN, WM_XBUTTONUP,
    XBUTTON1,
};

use crate::keys;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Trigger {
    /// Open the panel without a selection (tray, second app start).
    Open,
    WinY,
    CtrlAltY,
    XButton1,
    /// Esc was pressed anywhere; the window decides whether it cares.
    Escape,
}

static SENDER: OnceLock<mpsc::Sender<Trigger>> = OnceLock::new();
/// Y down was swallowed; its repeats and its key up are swallowed too.
static Y_SWALLOWED: AtomicBool = AtomicBool::new(false);
/// Win+Y was swallowed during the current Win hold: mask the Win release.
static WIN_USED: AtomicBool = AtomicBool::new(false);

/// Posts a trigger to the worker. Unbounded channel, so this never blocks.
pub fn post(trigger: Trigger) -> Result<(), String> {
    SENDER
        .get()
        .ok_or_else(|| "hook channel is not ready".to_string())?
        .send(trigger)
        .map_err(|_| "worker is gone".to_string())
}

/// Installs both hooks on a new thread and waits for the result. A hook failure is reported, the
/// app stays usable from the tray.
pub fn start(tx: mpsc::Sender<Trigger>) -> Result<(), String> {
    SENDER.set(tx).map_err(|_| "hook already started".to_string())?;
    let (ready_tx, ready_rx) = mpsc::channel();
    std::thread::spawn(move || {
        let installed = unsafe { install() };
        let ok = installed.is_ok();
        let _ = ready_tx.send(installed);
        if ok {
            message_loop();
        }
    });
    ready_rx.recv().map_err(|_| "hook thread died".to_string())?
}

unsafe fn install() -> Result<(), String> {
    let module = GetModuleHandleW(None).map_err(|e| format!("GetModuleHandle failed: {e}"))?;
    let module = Some(HINSTANCE(module.0));
    SetWindowsHookExW(WH_KEYBOARD_LL, Some(keyboard_proc), module, 0)
        .map_err(|e| format!("keyboard hook failed: {e}"))?;
    SetWindowsHookExW(WH_MOUSE_LL, Some(mouse_proc), module, 0)
        .map_err(|e| format!("mouse hook failed: {e}"))?;
    Ok(())
}

/// Low-level hooks are called through this thread's message queue, so it must keep pumping.
fn message_loop() {
    let mut msg = MSG::default();
    unsafe {
        while GetMessageW(&mut msg, None, 0, 0).0 > 0 {
            let _ = TranslateMessage(&msg);
            DispatchMessageW(&msg);
        }
    }
}

unsafe extern "system" fn keyboard_proc(code: i32, wparam: WPARAM, lparam: LPARAM) -> LRESULT {
    if code == HC_ACTION as i32 {
        let key = &*(lparam.0 as *const KBDLLHOOKSTRUCT);
        // Our own SendInput events carry the injected flag: never react to them.
        if !key.flags.contains(LLKHF_INJECTED) && swallow_key(key.vkCode, wparam.0 as u32) {
            return LRESULT(1);
        }
    }
    CallNextHookEx(None, code, wparam, lparam)
}

/// True when the key event must not reach the system.
fn swallow_key(vk: u32, msg: u32) -> bool {
    let down = msg == WM_KEYDOWN || msg == WM_SYSKEYDOWN;
    let up = msg == WM_KEYUP || msg == WM_SYSKEYUP;
    if vk == VK_Y.0 as u32 {
        if up {
            return Y_SWALLOWED.swap(false, Ordering::SeqCst);
        }
        if !down {
            return false;
        }
        if Y_SWALLOWED.load(Ordering::SeqCst) {
            return true; // auto-repeat of a swallowed press
        }
        let trigger = if keys::is_down(VK_LWIN) || keys::is_down(VK_RWIN) {
            WIN_USED.store(true, Ordering::SeqCst);
            Trigger::WinY
        } else if keys::is_down(VK_CONTROL) && keys::is_down(VK_MENU) {
            Trigger::CtrlAltY
        } else {
            return false;
        };
        Y_SWALLOWED.store(true, Ordering::SeqCst);
        let _ = post(trigger);
        return true;
    }
    if is_win(vk) && up && WIN_USED.swap(false, Ordering::SeqCst) {
        // The Win key goes up for real, but a key was used with it: no Start menu.
        keys::mask_start_menu();
    } else if vk == VK_ESCAPE.0 as u32 && down {
        let _ = post(Trigger::Escape);
    }
    false
}

fn is_win(vk: u32) -> bool {
    [VK_LWIN, VK_RWIN].contains(&VIRTUAL_KEY(vk as u16))
}

unsafe extern "system" fn mouse_proc(code: i32, wparam: WPARAM, lparam: LPARAM) -> LRESULT {
    if code == HC_ACTION as i32 {
        let mouse = &*(lparam.0 as *const MSLLHOOKSTRUCT);
        let msg = wparam.0 as u32;
        let is_x1 = (mouse.mouseData >> 16) as u16 == XBUTTON1;
        if mouse.flags & LLMHF_INJECTED == 0 && is_x1 && (msg == WM_XBUTTONDOWN || msg == WM_XBUTTONUP) {
            if msg == WM_XBUTTONDOWN {
                let _ = post(Trigger::XButton1);
            }
            return LRESULT(1);
        }
    }
    CallNextHookEx(None, code, wparam, lparam)
}
