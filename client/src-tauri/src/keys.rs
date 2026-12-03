// client/src-tauri/src/keys.rs
//! Synthetic keyboard input shared by the hook (start menu mask) and the capture (Ctrl+C).

use windows::Win32::UI::Input::KeyboardAndMouse::{
    GetAsyncKeyState, SendInput, INPUT, INPUT_0, INPUT_KEYBOARD, KEYBDINPUT, KEYBD_EVENT_FLAGS,
    KEYEVENTF_KEYUP, VIRTUAL_KEY,
};

/// Unassigned virtual key. Pressed between a Win down and up it stops
/// Windows from treating the Win press as a lone tap that opens the Start menu.
pub const MASK_VK: VIRTUAL_KEY = VIRTUAL_KEY(0xE8);

/// True when the key is physically or synthetically down right now.
pub fn is_down(vk: VIRTUAL_KEY) -> bool {
    (unsafe { GetAsyncKeyState(vk.0 as i32) } as u16 & 0x8000) != 0
}

fn key_event(vk: VIRTUAL_KEY, up: bool) -> INPUT {
    INPUT {
        r#type: INPUT_KEYBOARD,
        Anonymous: INPUT_0 {
            ki: KEYBDINPUT {
                wVk: vk,
                wScan: 0,
                dwFlags: if up { KEYEVENTF_KEYUP } else { KEYBD_EVENT_FLAGS(0) },
                time: 0,
                dwExtraInfo: 0,
            },
        },
    }
}

/// Sends the key events in order as one batch: `(key, true)` is a key up. Our keyboard hook skips
/// them because Windows marks them as injected.
pub fn send(events: &[(VIRTUAL_KEY, bool)]) {
    let inputs: Vec<INPUT> = events.iter().map(|&(vk, up)| key_event(vk, up)).collect();
    unsafe {
        SendInput(&inputs, std::mem::size_of::<INPUT>() as i32);
    }
}

pub fn mask_start_menu() {
    send(&[(MASK_VK, false), (MASK_VK, true)]);
}
