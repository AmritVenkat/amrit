//! Spotify inside the Akshaya window: Spotify's own web player (open.spotify.com) in a child
//! window laid over the page's Music tab. You sign in on Spotify's page, so Akshaya holds no
//! Spotify key, token or password, and nothing is changed or scripted on that page.
//! It is made when the Music tab is first opened, and it can't call any command here (its pages
//! are remote and it is in no capability; `main.rs` refuses the label as well).
//! Closing the Akshaya window while a song plays only hides it; it is freed once the music stops.

use serde_json::{json, Value};
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::sync::Mutex;
use std::time::Duration;
use tauri::webview::NewWindowResponse;
use tauri::{
    AppHandle, Emitter, EventTarget, Manager, PhysicalPosition, PhysicalSize, Url, WebviewUrl,
    WebviewWindow, WebviewWindowBuilder,
};
use tauri_plugin_opener::OpenerExt;

/// Each player gets its own label ("music-1", ...): Tauri clears up a closed window late, by
/// label, and would forget the next player if it had the same one.
const LABEL: &str = "music-";
static NUMBER: AtomicU64 = AtomicU64::new(0);
/// `amrit/ui_worker.py` finds the player by this window title.
const TITLE: &str = "Akshaya Music";
const HOME: &str = "https://open.spotify.com/";
/// Pages Spotify's sign-in goes through. Any other link opens in the normal browser.
const SIGN_IN: &[&str] = &["accounts.google.com", "appleid.apple.com", "www.facebook.com", "m.facebook.com"];
const TICK: Duration = Duration::from_secs(2);
/// Ticks a hidden, silent player is kept before its memory is freed (3 minutes).
const IDLE_TICKS: u32 = 90;
/// The daemon forgets a state it has not heard for 20 s.
const REPORT_TICKS: u32 = 5;

#[derive(Default)]
struct Player {
    want: Option<Url>,  // the page to open next
    title: String,      // what Spotify calls its page: "Song • Artist" while playing
    song: String,
    artist: String,
}
static PLAYER: Mutex<Player> = Mutex::new(Player { want: None, title: String::new(), song: String::new(), artist: String::new() });

fn player<T>(f: impl FnOnce(&mut Player) -> T) -> T {
    f(&mut PLAYER.lock().unwrap_or_else(|e| e.into_inner()))
}

fn spotify(url: &Url) -> bool {
    url.scheme() == "https" && url.host_str().is_some_and(|h| h == "spotify.com" || h.ends_with(".spotify.com"))
}

fn stays(url: &Url) -> bool {
    spotify(url) || url.scheme() == "about"
        || (url.scheme() == "https" && url.host_str().is_some_and(|h| SIGN_IN.contains(&h)))
}

/// "Believer • Imagine Dragons" -> the two parts. None when the title names no song.
fn song_of(title: &str) -> Option<(String, String)> {
    let (song, artist) = title.split_once(" \u{2022} ")?;
    Some((song.trim().to_string(), artist.trim().to_string()))
}

/// The page to show from `--music=<url>`: only Spotify's own player.
pub fn ask(args: &[String]) -> bool {
    let Some(raw) = args.iter().find_map(|a| a.strip_prefix("--music")) else { return false };
    let url = Url::parse(raw.trim_start_matches('=')).ok()
        .filter(|u| u.scheme() == "https" && u.host_str() == Some("open.spotify.com"));
    player(|p| p.want = url);
    true
}

fn window(app: &AppHandle) -> Option<WebviewWindow> {
    app.get_webview_window(&format!("{LABEL}{}", NUMBER.load(Ordering::SeqCst)))
}

pub fn is_player(label: &str) -> bool {
    label.starts_with(LABEL)
}

fn build(app: &AppHandle, panel: &WebviewWindow, url: Url) -> tauri::Result<WebviewWindow> {
    let (nav, pop) = (app.clone(), app.clone());
    let label = format!("{LABEL}{}", NUMBER.fetch_add(1, Ordering::SeqCst) + 1);
    WebviewWindowBuilder::new(app, label, WebviewUrl::External(url))
        .title(TITLE)
        .parent_raw(panel.hwnd()?)
        .additional_browser_args(crate::BROWSER_ARGS)
        .decorations(false)
        .shadow(false)
        .resizable(false)
        .visible(false)
        .on_navigation(move |url| {
            let ok = stays(url);
            if !ok && url.scheme() == "https" {
                let _ = nav.opener().open_url(url.as_str(), None::<&str>);
            }
            ok
        })
        .on_new_window(move |url, _| {
            if stays(&url) {
                if let Some(w) = window(&pop) {
                    let _ = w.navigate(url);
                }
            } else if url.scheme() == "https" {
                let _ = pop.opener().open_url(url.as_str(), None::<&str>);
            }
            NewWindowResponse::Deny
        })
        .on_document_title_changed(|_, title| {
            player(|p| {
                if let Some((song, artist)) = song_of(&title) {
                    (p.song, p.artist) = (song, artist);
                }
                p.title = title;
            });
        })
        .build()
}

/// Lay the player over this part of the Akshaya page (CSS pixels), making it if needed.
/// Async: a window made in a plain command blocks WebView2 on Windows.
#[tauri::command]
pub async fn music_place(app: AppHandle, window: WebviewWindow, x: f64, y: f64, w: f64, h: f64) -> Result<(), String> {
    if window.label() != "panel" {
        return Err("not allowed".into());
    }
    let say = |e: tauri::Error| e.to_string();
    let want = player(|p| p.want.take());
    let m = match self::window(&app) {
        Some(m) => {
            if let Some(u) = want {
                m.navigate(u).map_err(say)?;
            }
            m
        }
        None => {
            player(|p| *p = Player::default());
            let home = Url::parse(HOME).map_err(|e| e.to_string())?;
            build(&app, &window, want.unwrap_or(home)).map_err(say)?
        }
    };
    let s = window.scale_factor().map_err(say)?;
    let px = |v: f64| (v * s).round().clamp(0.0, 20000.0);
    m.set_size(PhysicalSize::new(px(w) as u32, px(h) as u32)).map_err(say)?;
    m.set_position(PhysicalPosition::new(px(x) as i32, px(y) as i32)).map_err(say)?;
    m.show().map_err(say)
}

/// Another tab is showing: out of sight, the song goes on.
#[tauri::command]
pub fn music_hide(app: AppHandle) {
    if let Some(w) = window(&app) {
        let _ = w.hide();
    }
}

/// Turn the player off and free its memory.
#[tauri::command]
pub fn music_close(app: AppHandle) {
    if let Some(w) = window(&app) {
        let _ = w.destroy();
    }
}

/// The three media keys, as on a keyboard: Windows gives them to whatever plays.
#[tauri::command]
pub fn music_key(action: String) {
    use windows::Win32::UI::Input::KeyboardAndMouse::{
        keybd_event, KEYEVENTF_EXTENDEDKEY, KEYEVENTF_KEYUP, VK_MEDIA_NEXT_TRACK, VK_MEDIA_PLAY_PAUSE,
        VK_MEDIA_PREV_TRACK,
    };
    let vk = match action.as_str() {
        "play_pause" => VK_MEDIA_PLAY_PAUSE,
        "next_track" => VK_MEDIA_NEXT_TRACK,
        "prev_track" => VK_MEDIA_PREV_TRACK,
        _ => return,
    };
    unsafe {
        keybd_event(vk.0 as u8, 0, KEYEVENTF_EXTENDEDKEY, 0);
        keybd_event(vk.0 as u8, 0, KEYEVENTF_EXTENDEDKEY | KEYEVENTF_KEYUP, 0);
    }
}

/// Is sound coming out of the player right now?
async fn playing(w: &WebviewWindow) -> bool {
    use webview2_com::Microsoft::Web::WebView2::Win32::ICoreWebView2_8;
    use windows::core::Interface;
    let (tx, rx) = tokio::sync::oneshot::channel();
    let sent = w.with_webview(move |v| {
        let on = unsafe {
            v.controller().CoreWebView2().and_then(|c| c.cast::<ICoreWebView2_8>()).and_then(|c| {
                let mut on = Default::default();
                c.IsDocumentPlayingAudio(&mut on).map(|_| on.as_bool())
            })
        };
        let _ = tx.send(on.unwrap_or(false));
    });
    sent.is_ok() && matches!(tokio::time::timeout(Duration::from_secs(2), rx).await, Ok(Ok(true)))
}

/// The Akshaya window was asked to close: true when it should only hide, because a song plays.
/// `music_loop` keeps the answer fresh.
pub fn keep_open(app: &AppHandle) -> bool {
    window(app).is_some() && PLAYING.load(Ordering::Relaxed)
}
static PLAYING: AtomicBool = AtomicBool::new(false);

/// Tells the page and the daemon (for the phone) what plays, and frees a player nobody uses.
pub async fn music_loop(app: AppHandle) {
    let (mut last, mut quiet, mut since) = (Value::Null, 0u32, 0u32);
    loop {
        tokio::time::sleep(TICK).await;
        let w = window(&app);
        let on = match &w {
            Some(w) => playing(w).await,
            None => false,
        };
        PLAYING.store(on, Ordering::Relaxed);
        let now = player(|p| json!({"open": w.is_some(), "playing": on, "title": p.song, "artist": p.artist}));
        since += 1;
        if now != last || (w.is_some() && since >= REPORT_TICKS) {
            since = 0;
            let _ = app.emit_to(EventTarget::webview_window("panel"), "amrit://music", now.clone());
            let _ = crate::daemon::call("music_report", now.clone()).await;
            last = now;
        }
        let hidden = app.get_webview_window("panel").is_some_and(|p| !p.is_visible().unwrap_or(true));
        quiet = if hidden && !on { quiet + 1 } else { 0 };
        if quiet >= IDLE_TICKS {
            quiet = 0;
            music_close(app.clone());
            if let Some(p) = app.get_webview_window("panel") {
                let _ = p.destroy();
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_spotify_and_its_sign_in_stay_inside() {
        let ok = |s: &str| stays(&Url::parse(s).unwrap());
        assert!(ok("https://open.spotify.com/search/believer/tracks"));
        assert!(ok("https://accounts.spotify.com/en/login"));
        assert!(ok("https://accounts.google.com/o/oauth2"));
        assert!(!ok("http://open.spotify.com/"));
        assert!(!ok("https://open.spotify.com.evil.example/"));
        assert!(!ok("https://notspotify.com/"));
        assert!(!ok("file:///C:/Windows/win.ini"));
    }

    #[test]
    fn a_title_names_the_song_only_while_it_plays() {
        assert_eq!(song_of("Believer \u{2022} Imagine Dragons"), Some(("Believer".into(), "Imagine Dragons".into())));
        assert_eq!(song_of("Spotify \u{2013} Web Player: Music for everyone"), None);
    }

    #[test]
    fn music_argument_takes_only_the_player() {
        let args = |s: &str| vec!["app.exe".to_string(), s.to_string()];
        assert!(ask(&args("--music=https://open.spotify.com/collection/tracks")));
        assert!(player(|p| p.want.take()).is_some());
        assert!(ask(&args("--music=https://evil.example/")) && player(|p| p.want.take()).is_none());
        assert!(!ask(&args("--hidden")));
    }
}
