# ImageDesk

ImageDesk is a small desktop utility that combines batch image conversion with random desktop wallpaper rotation. Windows is the primary target. Linux desktop support and macOS support are implemented through separate wallpaper-setting adapters.

## Technology choices

- **Python 3.10+** keeps the conversion and platform adapters small and easy to maintain.
- **PySide6 (Qt)** provides the native folder/file dialogs, desktop window, background threads, timers and system-tray integration.
- **ImageMagick** performs the actual image decoding and JPEG encoding. It is invoked with an argument array (`shell=False`), not through a shell, with Windows console-window suppression enabled for the child process.
- **PyInstaller** packages the Python/Qt application for Windows. ImageMagick is intentionally an external dependency rather than bundled: its binaries and codec delegates add substantial size, and keeping the system installation independently updateable avoids bundling and licensing surprises.

## Features

### Four-tab desktop interface

- **Converter** keeps source and output folders, JPEG quality, transparency background, batch replacement, cancellation, and live progress together.
- **Wallpaper** contains the wallpaper source, interval and start behavior, rotation controls, current wallpaper preview, and next-change status.
- **Settings** contains the global tray preference and ImageMagick executable configuration.
- **Activity** shows recorded conversion sessions and wallpaper changes alongside recent conversion errors and diagnostic status.
- Activity records are appended to `activity.jsonl` in the application configuration directory. Existing conversion failures continue to use `conversion-errors.log`.
- The tab pages retain their widgets while hidden; conversion workers, wallpaper workers, and the rotation timer remain owned by the main window and continue while navigating.

### Batch conversion

- Recursively scans supported image extensions, in natural filename order.
- Creates `1.jpg`, `2.jpg`, `3.jpg`, … in the configured output directory.
- Uses ImageMagick with EXIF auto-orientation, JPEG quality 98 by default, 4:4:4 chroma sampling and configurable alpha compositing background.
- Keeps source dimensions and aspect ratio; no resize or crop is applied.
- Converts the first frame of animated images (GIF and other multi-frame formats).
- Continues after an individual file fails and reports/logs the failures.
- Converts into a staging directory, then commits the output batch. A previous ImageDesk batch is replaced only after confirmation. Files not recorded in ImageDesk's manifest are never overwritten; a conflicting `1.jpg`, for example, stops the batch with a clear message.
- If the output folder is inside the source folder, it is excluded from scanning. The source and output folders cannot be identical.

### Wallpaper rotation

- Selects a random JPEG, PNG or BMP wallpaper uniformly from the current folder contents using `secrets.randbelow`. JPEG is the standard conversion output.
- Excludes the previously selected image when at least two images are available.
- Re-scans the wallpaper directory on every change, so files added or removed are picked up without restarting.
- Defaults to the conversion output folder; a separate folder can be selected.
- Supports 1 minute through 24 hours (default 10 minutes), immediate-start or wait-first behavior, manual change, pause, resume and stop.
- Remembers whether rotation was enabled and restores it on next launch.
- On Windows, uses `SystemParametersInfoW`. Linux implementations cover GNOME, Unity, Cinnamon, MATE and KDE Plasma. macOS uses `osascript`.
- The Windows/Linux/macOS wallpaper call runs in a worker thread. A timer tick is skipped if a previous wallpaper operation is still running.

### System tray

When a system tray is available, minimizing or closing the window hides ImageDesk to the tray by default. The tray menu provides Show, Change wallpaper now, Pause/Resume and Exit. Turning off the tray preference makes closing the window exit the application.

## Project structure

```text
ImageDesk/
├── imagedesk/
│   ├── __init__.py
│   ├── __main__.py
│   ├── application.py
│   ├── core/
│   │   ├── conversion/
│   │   │   ├── converter/
│   │   │   │   ├── batch.py
│   │   │   │   └── manifest.py
│   │   │   ├── naming.py
│   │   │   └── scanner.py
│   │   ├── models/
│   │   │   ├── conversion.py
│   │   │   └── settings.py
│   │   └── wallpaper/
│   │       ├── scheduler.py
│   │       └── selector.py
│   ├── services/
│   │   ├── imagemagick.py
│   │   ├── logging.py
│   │   ├── settings.py
│   │   └── wallpaper/
│   │       ├── base.py
│   │       ├── factory.py
│   │       ├── linux.py
│   │       ├── macos.py
│   │       └── windows.py
│   └── ui/
│       ├── main_window/
│       │   ├── window.py
│       │   ├── conversion/
│       │   │   ├── setup.py
│       │   │   ├── scan.py
│       │   │   └── results.py
│       │   ├── wallpaper.py
│       │   ├── settings.py
│       │   ├── activity.py
│       │   └── lifecycle.py
│       ├── components/
│       ├── pages/
│       ├── styles/
│       ├── tray.py
│       └── workers/
│           └── qt_workers.py
├── tests/
│   ├── test_scanning.py
│   ├── test_selection.py
│   ├── test_settings.py
│   ├── test_imagemagick.py
│   ├── test_conversion_integration.py
│   ├── test_ui_components.py
│   └── test_ui_pages.py
├── run_app.py
├── requirements.txt
├── requirements-dev.txt
├── pyproject.toml
├── packaging/
│   └── ImageDesk.spec
└── scripts/
    └── build_windows.ps1
```

### Architecture

- **Core** (`imagedesk/core`) owns image scanning, natural sorting, output naming, batch orchestration, wallpaper selection, interval validation and shared data models. It has no Qt dependency.
- **Services** (`imagedesk/services`) wrap ImageMagick, JSON settings, conversion logging, and operating-system wallpaper APIs. The Windows, Linux and macOS implementations are selected through a small factory.
- **UI** (`imagedesk/ui`) owns the PySide6 window, tray controller, timers, and `QThread` workers. Workers call the core workflows; UI widgets do not run ImageMagick conversion commands or set desktop wallpapers.
- **Application** (`imagedesk/application.py`) creates `QApplication`, loads persisted settings, constructs the window, and runs the event loop. `python -m imagedesk` enters through `imagedesk/__main__.py`.

## Install ImageMagick

ImageDesk does not silently fall back to another converter. It checks for `magick` on `PATH` and shows an actionable error if it cannot find or start ImageMagick.

### Windows

1. Download the Windows installer from the [official ImageMagick download page](https://imagemagick.org/script/download.php#windows).
2. Install a current 64-bit build. Ensure the installer adds ImageMagick to `PATH` (or note the installed location of `magick.exe`).
3. Open a new PowerShell window and verify:

   ```powershell
   magick -version
   ```

4. If ImageMagick is not on `PATH`, open ImageDesk's **ImageMagick executable** picker and select `magick.exe` directly.

### Linux

Install ImageMagick using the distribution package manager, then verify `magick -version`. For example, on Debian/Ubuntu:

```bash
sudo apt update
sudo apt install imagemagick
magick -version
```

Some distributions restrict certain formats through ImageMagick policy. In that case ImageMagick will report a per-file error; ImageDesk logs it and continues with other files.

### macOS

Install ImageMagick using the official package or Homebrew (`brew install imagemagick`), then verify `magick -version`.

## Run from source

Python 3.10 or newer is required. From the project root:

```bash
python -m venv .venv
```

Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m imagedesk
```

Linux/macOS:

```bash
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m imagedesk
```

Alternatively, install the project in editable mode with `python -m pip install -e .` and run `imagedesk`.

## Build a Windows application

Build on Windows for the most reliable Windows executable. From PowerShell in the project directory:

```powershell
.\.venv\Scripts\Activate.ps1
.\scripts\build_windows.ps1
```

The result is:

```text
dist\ImageDesk\ImageDesk.exe
```

This is a one-folder distribution; distribute the entire `dist\ImageDesk` folder, not just the `.exe`. Install ImageMagick separately on the target computer, or configure its `magick.exe` path in ImageDesk. To build a single-file package instead, use PyInstaller's `--onefile` option, but startup is slower and Qt packaging is less convenient.

The spec uses PyInstaller's built-in PySide6 hooks and excludes Qt modules not imported by ImageDesk. The Windows file/product version and description are read from `pyproject.toml`. Place the application and tray icon at `packaging\assets\icon.ico`; it is embedded as the executable icon and bundled for the system tray. Without it, PyInstaller's default windowed icon and the Qt fallback icon are used.

## Run tests

The core tests do not require a running desktop session. The integration tests run automatically when ImageMagick is installed; otherwise they are skipped.

```bash
python -m unittest discover -s tests -v
```

Tests cover recursive enumeration and natural sorting, exclusion of an output subfolder, sequential names, random selection and duplicate prevention, interval bounds, settings persistence, platform adapter selection, safe ImageMagick argument construction, output collision protection and real ImageMagick conversions.

## Configuration and logs

Settings are stored as JSON in the per-user application configuration directory:

- Windows: `%APPDATA%\ImageDesk\settings.json`
- macOS: `~/Library/Application Support/ImageDesk/settings.json`
- Linux: `$XDG_CONFIG_HOME/imagedesk/settings.json` or `~/.config/imagedesk/settings.json`

Conversion failures are appended to `conversion-errors.log` in that same directory. The manifest records SHA-256 hashes so a previously generated file that a user has edited is treated as unrelated and protected from replacement. The output folder contains `.imagedesk-manifest.json`, which records the files generated by the last successful ImageDesk batch. Do not delete this manifest if you want ImageDesk to distinguish its prior output from unrelated JPEG files on the next run.

## Automatic startup

Enable or disable **Launch ImageDesk when the operating system starts** in Settings > Startup behaviour. The registration is per user and does not require administrator access:

- Windows: `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`, value `ImageDesk`.
- Linux: `$XDG_CONFIG_HOME/autostart/imagedesk.desktop` or `~/.config/autostart/imagedesk.desktop`.
- macOS: `~/Library/LaunchAgents/com.imagedesk.ImageDesk.plist`.

Turn the setting off in ImageDesk to remove its entry. You can also remove the named ImageDesk entry in Windows Registry Editor, delete `imagedesk.desktop` from the XDG Autostart folder, or delete the ImageDesk plist from `~/Library/LaunchAgents`. The separate **Start minimized to the system tray** and **Automatically resume wallpaper rotation** settings control presentation and rotation recovery. A rotation explicitly stopped before shutdown stays stopped; a paused rotation stays paused.

## Limitations and notes

- Windows is the main supported target. Build the Windows executable on Windows; wallpaper setting uses the Windows desktop API.
- Linux wallpaper support depends on the desktop environment and its command-line tools. GNOME-family desktops use `gsettings`; KDE Plasma uses `qdbus`/`qdbus6`; MATE uses its GSettings schema. Other desktop environments report a clear unsupported-environment error.
- The first frame is used for animated and multi-frame inputs. PDF/PostScript, HEIC/HEIF, SVG, camera RAW and other less common formats depend on the delegates and policy of the installed ImageMagick build. Wallpaper rotation accepts JPEG, PNG and BMP files so the selected desktop format is broadly supported by the operating systems.
- A source JPEG is decoded and re-encoded; this is not a byte-preserving copy. Quality 98 and 4:4:4 sampling are selected to limit additional visible loss.
- Source enumeration and output conflict checks run in a background scan thread; the decode/encode workload and wallpaper operation run in separate background threads.
