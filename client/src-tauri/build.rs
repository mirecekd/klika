// client/src-tauri/build.rs
use tauri_build::{AppManifest, Attributes};

fn main() {
    // Explicit app-command ACL: only `set_token` exists, and the capability grants it to the local page only.
    let manifest = AppManifest::new().commands(&["set_token"]);
    tauri_build::try_build(Attributes::new().app_manifest(manifest)).expect("tauri build failed");
}
