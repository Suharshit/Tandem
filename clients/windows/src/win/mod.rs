//! The real Windows backends. Compiled on Windows only; every decision they
//! make lives in the OS-neutral modules next to this one, tested on any OS.

pub mod ax;
pub mod capture;
pub mod input;
pub mod jpeg;
pub mod monitor;
pub mod probe;

use freefall_client_core::backend::Backends;
use freefall_client_core::privacy::TargetBinding;
use windows::Win32::System::Com::{COINIT_MULTITHREADED, CoInitializeEx};
use windows::Win32::UI::HiDpi::{DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2, SetProcessDpiAwarenessContext};
use windows::Win32::UI::Shell::ShellExecuteW;
use windows::Win32::UI::WindowsAndMessaging::{SW_SHOWNOACTIVATE, ShowWindow};
use windows::core::PCWSTR;

use crate::winlist;

/// Once per process, on the thread that runs the session: per-monitor DPI
/// awareness (every coordinate is a physical pixel) and a COM apartment.
pub fn init() -> Result<(), String> {
    // SAFETY: process-wide settings, called before any window or COM object.
    unsafe {
        // Fails when already set (by a manifest): fine either way.
        let _ = SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
        let hr = CoInitializeEx(None, COINIT_MULTITHREADED);
        if hr.is_err() {
            return Err(format!("COM: {}", windows::core::Error::from(hr)));
        }
    }
    Ok(())
}

/// The app instance for `--private NAME`: the process of the topmost visible
/// window whose executable is NAME.exe. When the app is open but minimized,
/// its window is restored without activating it (the app the user is in
/// stays in front), since a minimized window cannot be captured or clicked.
/// When it is not open at all, it is started (see `launch`).
pub fn find_target(name: &str) -> Result<TargetBinding, String> {
    let error = match winlist::find_target(&probe::windows(), name, &probe::image_path) {
        Ok(target) => return Ok(target),
        Err(e) => e,
    };
    let Some(h) = winlist::minimized_window(&probe::raw_windows(), name, &probe::image_path) else {
        return launch(name, error);
    };
    // SAFETY: plain call on a window handle just listed; a stale one fails harmlessly.
    unsafe {
        let _ = ShowWindow(probe::hwnd(h), SW_SHOWNOACTIVATE);
    }
    for _ in 0..40 {
        std::thread::sleep(std::time::Duration::from_millis(50));
        if let Ok(target) = winlist::find_target(&probe::windows(), name, &probe::image_path) {
            eprintln!("{name} was minimized: restored it behind your current window");
            return Ok(target);
        }
    }
    Err(format!(
        "{name:?} is minimized and could not be restored; click it on the taskbar, then run again"
    ))
}

/// `--private NAME` with no window of NAME open: start the program (a bare
/// name only, see `winlist::launch_name`) and bind to its first window.
fn launch(name: &str, error: String) -> Result<TargetBinding, String> {
    let Some(program) = winlist::launch_name(name) else {
        return Err(error);
    };
    let wide: Vec<u16> = program.encode_utf16().chain(std::iter::once(0)).collect();
    let open: Vec<u16> = "open\0".encode_utf16().collect();
    // SAFETY: both strings are NUL-terminated and live across the call.
    let started = unsafe {
        ShellExecuteW(
            None,
            PCWSTR(open.as_ptr()),
            PCWSTR(wide.as_ptr()),
            PCWSTR::null(),
            PCWSTR::null(),
            // Not activated where the app honours it, so the terminal keeps
            // the keyboard for a confirmation prompt.
            SW_SHOWNOACTIVATE,
        )
    };
    if started.0 as usize <= 32 {
        return Err(format!(
            "{name:?} is not open and could not be started; open it yourself, then run again"
        ));
    }
    eprintln!("{name} was not open: starting it");
    for _ in 0..200 {
        std::thread::sleep(std::time::Duration::from_millis(50));
        if let Ok(target) = winlist::find_target(&probe::windows(), name, &probe::image_path) {
            return Ok(target);
        }
    }
    Err(format!(
        "started {name:?}, but no window of it appeared within 10 seconds; run again once it is open"
    ))
}

/// Capture, UI Automation, input and the process probe. `target` is the
/// bound instance in Private mode; None for full screen.
pub fn backends(target: Option<TargetBinding>, background: bool) -> Result<Backends, String> {
    Ok(Backends {
        capture: Box::new(capture::WinCapture::new(target)?),
        ax: Box::new(ax::WinAx::new(background)?),
        input: Box::new(input::WinInput::default()),
        probe: Box::new(probe::WinProbe),
    })
}
