#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]
use serde_json::{json, Value};
#[tauri::command]
async fn design(route: String, payload: Value) -> Result<Value, Value> {
    if route.starts_with("history/") || route == "batch" {
        return Err(json!({"code":"LOCKED","pointer":"/permission"}));
    }
    if payload.to_string().len() > 50331648 {
        return Err(json!({"code":"LIMIT"}));
    }
    tauri::async_runtime::spawn_blocking(move || silk_engine::execute(&route, &payload))
        .await
        .map_err(|_| json!({"code":"OPERATION"}))?
}
#[tauri::command]
fn testing() -> bool {
    std::env::args().any(|v| v == "--smoke-test")
}
#[tauri::command]
fn ready(app: tauri::AppHandle, message: String) {
    if std::env::args().any(|v| v == "--smoke-test") {
        println!("Desktop editor {message}");
        app.exit(if message == "ok" { 0 } else { 1 });
    }
}
fn main() {
    if std::env::args().any(|v| v == "--smoke-test") {
        std::thread::spawn(|| {
            std::thread::sleep(std::time::Duration::from_secs(30));
            std::process::exit(3);
        });
    }
    tauri::Builder::default()
        .invoke_handler(tauri::generate_handler![design, ready, testing])
        .run(tauri::generate_context!())
        .expect("desktop startup");
}
