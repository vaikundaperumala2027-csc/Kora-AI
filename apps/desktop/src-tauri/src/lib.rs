use std::process::Command;

#[cfg(target_os = "windows")]
#[link(name = "user32")]
extern "system" {
    fn keybd_event(virtual_key: u8, scan_code: u8, flags: u32, extra_info: usize);
}

#[tauri::command]
fn execute_voice_action(action: String, query: Option<String>) -> Result<String, String> {
    match action.as_str() {
        "show_desktop" => show_windows_desktop(),
        "open_desktop_folder" => {
            launch_explorer("shell:Desktop")?;
            Ok("Opened the Desktop folder in File Explorer.".to_string())
        }
        "open_gmail" => {
            launch_explorer("https://mail.google.com/")?;
            Ok("Opened Gmail in your default browser.".to_string())
        }
        "youtube_search" => {
            let song = query
                .as_deref()
                .map(str::trim)
                .filter(|value| !value.is_empty() && value.chars().count() <= 160)
                .ok_or_else(|| "Enter a YouTube song search of up to 160 characters.".to_string())?;
            if song.chars().any(char::is_control) {
                return Err("The YouTube search contains unsupported characters.".to_string());
            }
            let encoded_query = encode_query(song);
            launch_explorer(&format!(
                "https://www.youtube.com/results?search_query={encoded_query}"
            ))?;
            Ok("Opened YouTube search results. Select a result to start playback.".to_string())
        }
        _ => Err("That voice action is not on KORA's approved list.".to_string()),
    }
}

#[cfg(target_os = "windows")]
fn show_windows_desktop() -> Result<String, String> {
    const KEY_UP: u32 = 0x0002;
    const VK_LWIN: u8 = 0x5B;
    const VK_D: u8 = 0x44;

    unsafe {
        keybd_event(VK_LWIN, 0, 0, 0);
        keybd_event(VK_D, 0, 0, 0);
        keybd_event(VK_D, 0, KEY_UP, 0);
        keybd_event(VK_LWIN, 0, KEY_UP, 0);
    }
    Ok("Showed the Windows desktop.".to_string())
}

#[cfg(not(target_os = "windows"))]
fn show_windows_desktop() -> Result<String, String> {
    Err("Showing the desktop is currently available only in the Windows app.".to_string())
}

#[cfg(target_os = "windows")]
fn launch_explorer(target: &str) -> Result<(), String> {
    Command::new("explorer.exe")
        .arg(target)
        .spawn()
        .map(|_| ())
        .map_err(|error| format!("Could not open the approved destination: {error}"))
}

#[cfg(not(target_os = "windows"))]
fn launch_explorer(_target: &str) -> Result<(), String> {
    Err("Opening desktop actions is currently available only in the Windows app.".to_string())
}

fn encode_query(query: &str) -> String {
    query
        .as_bytes()
        .iter()
        .map(|byte| {
            if byte.is_ascii_alphanumeric() || matches!(*byte, b'-' | b'_' | b'.' | b'~') {
                (*byte as char).to_string()
            } else {
                format!("%{byte:02X}")
            }
        })
        .collect()
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .invoke_handler(tauri::generate_handler![execute_voice_action])
        .run(tauri::generate_context!())
        .expect("error while running KORA desktop application");
}
