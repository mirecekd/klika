// client/src-tauri/src/capture.rs
//! Reads the current selection of the foreground app: Ctrl+C, wait for the clipboard to change,
//! read the text, put the previous clipboard text back.
//! Known limit: only text is restored; other clipboard formats are replaced by the selection.

use std::time::{Duration, Instant};
use windows::Win32::Foundation::{HANDLE, HGLOBAL};
use windows::Win32::System::DataExchange::{
    CloseClipboard, EmptyClipboard, GetClipboardData, GetClipboardSequenceNumber, OpenClipboard,
    SetClipboardData,
};
use windows::Win32::System::Memory::{GlobalAlloc, GlobalLock, GlobalSize, GlobalUnlock, GMEM_MOVEABLE};
use windows::Win32::System::Ole::CF_UNICODETEXT;
use windows::Win32::UI::Input::KeyboardAndMouse::{
    VIRTUAL_KEY, VK_C, VK_CONTROL, VK_LMENU, VK_LWIN, VK_RMENU, VK_RWIN,
};

use crate::keys;

const COPY_TIMEOUT: Duration = Duration::from_millis(300);

/// Open clipboard; closed on drop.
struct Clipboard;

impl Clipboard {
    fn open() -> Option<Clipboard> {
        for _ in 0..10 {
            if unsafe { OpenClipboard(None) }.is_ok() {
                return Some(Clipboard);
            }
            std::thread::sleep(Duration::from_millis(10));
        }
        None
    }
}

impl Drop for Clipboard {
    fn drop(&mut self) {
        let _ = unsafe { CloseClipboard() };
    }
}

fn read_text() -> Option<String> {
    let _clip = Clipboard::open()?;
    unsafe {
        let handle = GetClipboardData(CF_UNICODETEXT.0 as u32).ok()?;
        let global = HGLOBAL(handle.0);
        let ptr = GlobalLock(global) as *const u16;
        if ptr.is_null() {
            return None;
        }
        let units = std::slice::from_raw_parts(ptr, GlobalSize(global) / 2);
        let len = units.iter().position(|&c| c == 0).unwrap_or(units.len());
        let text = String::from_utf16_lossy(&units[..len]);
        let _ = GlobalUnlock(global);
        Some(text)
    }
}

fn write_text(text: &str) -> bool {
    let Some(_clip) = Clipboard::open() else { return false };
    let units: Vec<u16> = text.encode_utf16().chain(std::iter::once(0)).collect();
    unsafe {
        let _ = EmptyClipboard();
        let Ok(global) = GlobalAlloc(GMEM_MOVEABLE, units.len() * 2) else { return false };
        let ptr = GlobalLock(global) as *mut u16;
        if ptr.is_null() {
            return false;
        }
        std::ptr::copy_nonoverlapping(units.as_ptr(), ptr, units.len());
        let _ = GlobalUnlock(global);
        // On success the clipboard owns the memory.
        SetClipboardData(CF_UNICODETEXT.0 as u32, Some(HANDLE(global.0))).is_ok()
    }
}

/// Releases Win/Alt that are still held from the hotkey, then sends Ctrl+C.
fn send_copy() {
    let mut events: Vec<(VIRTUAL_KEY, bool)> = Vec::new();
    let held: Vec<VIRTUAL_KEY> = [VK_LWIN, VK_RWIN, VK_LMENU, VK_RMENU]
        .into_iter()
        .filter(|&vk| keys::is_down(vk))
        .collect();
    if !held.is_empty() {
        // A Win/Alt release without another key in between would open the Start menu / menu bar.
        events.push((keys::MASK_VK, false));
        events.push((keys::MASK_VK, true));
        events.extend(held.into_iter().map(|vk| (vk, true)));
    }
    if !keys::is_down(VK_CONTROL) {
        events.push((VK_CONTROL, false));
    }
    events.push((VK_C, false));
    events.push((VK_C, true));
    if !keys::is_down(VK_CONTROL) {
        events.push((VK_CONTROL, true));
    }
    keys::send(&events);
}

/// The selected text (trimmed, at most 8000 characters), or `None` when nothing was copied.
pub fn capture_selection() -> Option<String> {
    let before = unsafe { GetClipboardSequenceNumber() };
    let previous = read_text();
    send_copy();
    let deadline = Instant::now() + COPY_TIMEOUT;
    while unsafe { GetClipboardSequenceNumber() } == before {
        if Instant::now() >= deadline {
            return None;
        }
        std::thread::sleep(Duration::from_millis(10));
    }
    let selection = read_text();
    if let Some(prev) = previous {
        write_text(&prev);
    }
    selection.and_then(|s| klika_core::urls::cap_selection(&s))
}
