// client/core/src/lib.rs
//! Pure logic of the KLIKA client. No OS or Tauri dependencies, so `cargo test` runs on Linux.

pub mod config;
pub mod geometry;
pub mod token_check;
pub mod urls;
