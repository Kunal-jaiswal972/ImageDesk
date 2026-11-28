# ImageDesk

ImageDesk is a small desktop utility that combines batch image conversion with random desktop wallpaper rotation. Windows is the primary target. Linux desktop support and macOS support are implemented through separate wallpaper-setting adapters.

## Technology choices

- **Python 3.10+** keeps the conversion and platform adapters small and easy to maintain.
- **PySide6 (Qt)** provides the native folder/file dialogs, desktop window, background threads, timers and system-tray integration.
- **ImageMagick** performs the actual image decoding and JPEG encoding. It is invoked with an argument array (`shell=False`), not through a shell, with Windows console-window suppression enabled for the child process.
- **PyInstaller** packages the Python/Qt application on each target operating system. Windows is wrapped in an Inno Setup installer, Linux in an AppImage, and macOS in a DMG. ImageMagick remains an external dependency and must be installed separately.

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
When a system tray is available, minimizing or closing the window hides ImageDesk to the tray by default. The tray menu provides Previous, Pause/Resume, Next, Show ImageDesk and Exit. Turning off the tray preference makes closing the window exit the application.

On Windows, the taskbar thumbnail toolbar provides the same Previous, Pause/Resume and Next wallpaper actions while the main window is visible. The tray and thumbnail toolbar dispatch to the same wallpaper controller and remain unavailable independently; hiding the window removes the thumbnail toolbar while tray controls continue working.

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

ImageDesk does not silently fall back to another converter. It checks for `magick` on `PATH` and shows an actionable error and installation guide if it cannot find or start ImageMagick. The desktop packages contain the Python and Qt runtime, but they are **not standalone**: image conversion requires a separately installed ImageMagick command-line program.

### Windows

1. Download the Windows installer from the [official ImageMagick download page](https://imagemagick.org/script/download.php#windows).
2. Install a current 64-bit build. Ensure the installer adds ImageMagick to `PATH` (or note the installed location of `magick.exe`).
3. Open a new PowerShell window and verify:

   ```powershell
   magick -version
   ```

4. If ImageMagick is not on `PATH`, open ImageDesk's **ImageMagick executable** picker and select `magick.exe` directly.

ImageDesk checks `PATH` for `magick.exe`; the custom executable field also accepts an absolute path. The packaged installer does not silently install or bundle ImageMagick.

### Linux

Install ImageMagick using the distribution package manager, then verify `magick -version`. For example, on Debian/Ubuntu:

```bash
sudo apt update
sudo apt install imagemagick
magick -version
```

Some distributions restrict certain formats through ImageMagick policy. In that case ImageMagick will report a per-file error; ImageDesk logs it and continues with other files. Less common formats can require additional delegate libraries supplied by the distribution (for example Ghostscript for PDF/PostScript); codec and policy availability varies by build.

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

## Release packages

Build on the operating system you are packaging for. PyInstaller does not cross-compile these application bundles. The `dist` folder is an internal build area; distribute the final file under `dist/release`:

| Platform | Build command | User-facing artifact |
| --- | --- | --- |
| Windows | `./scripts/build_windows.ps1` in PowerShell | `dist/release/ImageDesk-Setup.exe` |
| Linux | `bash scripts/build_linux.sh` | `dist/release/ImageDesk.AppImage` |
| macOS | `bash scripts/build_macos.sh` | `dist/release/ImageDesk.dmg` |

The Windows PyInstaller onedir bundle is created temporarily in `dist/ImageDesk` for the installer step and removed after Inno Setup successfully creates `dist/release/ImageDesk-Setup.exe`. A PyInstaller one-file build was considered but not selected: Qt apps still need ImageMagick installed separately, and a native installer provides clearer upgrades, shortcuts, and uninstall behavior.

The Windows build requires Inno Setup 6 (`ISCC.exe`) as well as the Python build requirements. It installs per-user under `%LOCALAPPDATA%\Programs\ImageDesk`, creates a Start Menu shortcut and offers an optional desktop shortcut. Upgrades preserve `%APPDATA%\ImageDesk` settings. Uninstalling from Settings or Windows removes that app data and ImageDesk's installed files/startup registration; converted images and wallpaper source files are retained. Before uninstall, ImageDesk removes only stale `.imgdesk-stage-*` folders in its configured output directory.

To build a one-file Windows check executable without creating the installer, run `./scripts/build_windows.ps1 -OneFile` in PowerShell. It writes `dist/check/ImageDesk.exe`; this is a separate check artifact, and ImageMagick is still required on the machine.

The Linux build requires `linuxdeploy` and `appimagetool`; the script enables AppImage extraction mode for build tools, so it does not require FUSE on the build host. The AppImage contains the PyInstaller application, Qt libraries/plugins, desktop entry, and icon. Runtime settings stay in `$XDG_CONFIG_HOME/imagedesk` or `~/.config/imagedesk`. End users may need FUSE 2 support for direct execution; AppImage extraction mode is the fallback on systems without it. The CI build targets x86-64 on Ubuntu 22.04, so older distributions with an older glibc may not run it.

The macOS build creates an `ImageDesk.app` with its Qt resources and wraps it in a DMG. GitHub Actions currently builds x86-64 on an Intel runner; Apple Silicon users can run it through Rosetta, and a separate arm64 build would be needed for native Apple Silicon. It is unsigned unless `CODE_SIGN_IDENTITY` is set. For public distribution, sign with a Developer ID certificate and hardened runtime, then notarize and staple the DMG using Apple's `notarytool`; see [macOS release notes](packaging/macos/README.md). Gatekeeper may warn or block unsigned downloads.

`imagedesk/_version.py` is the sole version source; `pyproject.toml` derives package metadata from it. The version labels, Windows executable metadata, installer metadata, and macOS bundle metadata use that same version. GitHub Actions builds each package on a native Windows, Linux, or macOS runner and attaches only the final package files to version tags (`v*`).

### Publishing a GitHub release

The release workflow runs when a `v*` tag is pushed. It builds the Windows installer, Linux AppImage, and macOS DMG on GitHub Actions; building locally is optional. To publish a later version:

1. Finish and push the release changes to `main`. Update `imagedesk/_version.py` to the new version (for example, `1.0.1`) and commit that change with the rest of the release changes.
2. Confirm the working tree is clean and `main` is up to date:

   ```bash
   git switch main
   git pull --ff-only origin main
   git status
   ```

3. Create an annotated tag whose version matches `imagedesk/_version.py`, then push it. For version `1.0.1`:

   ```bash
   git tag -a v1.0.1 -m "ImageDesk v1.0.1"
   git push origin v1.0.1
   ```

   The push should report a new tag, similar to:

   ```text
   * [new tag]         v1.0.1 -> v1.0.1
   ```

4. Open **Actions → Native release packages** on GitHub. The run should show Windows, Linux, and macOS build jobs, followed by the `release` job. Wait for all jobs to finish successfully.
5. Open **Releases**. The workflow creates a release for `v1.0.1` with these assets:

   ```text
   ImageDesk-Setup.exe
   ImageDesk.AppImage
   ImageDesk.dmg
   ```

   For a polished release page, edit the release title to `ImageDesk v1.0.1` and add a short summary of the changes plus any important install notes. Mention that ImageMagick must be installed separately. Include platform notes when relevant, such as the unsigned Intel-only macOS build.

Use a new version tag for each release; do not reuse or move a published tag. Running the workflow manually builds downloadable workflow artifacts, but does not publish a GitHub Release.

ImageMagick is intentionally not bundled. Its [official license](https://imagemagick.org/license/) allows redistribution but requires including its license and clear attribution. A current official Windows portable Q16-HDRI archive is about 12 MB compressed; its unpacked footprint is larger, and the corresponding Linux/macOS builds and delegate libraries vary. A bundled build would need pinned, reviewed per-platform binaries, codec delegates, and security policy. Keeping it external avoids maintaining that separate codec stack; users must install ImageMagick separately and available formats depend on that installation. See [official downloads](https://imagemagick.org/script/download.php) and the [official archive listing](https://download.imagemagick.org/archive/binaries/).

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

Application errors are written to the rotating `imagedesk.log` file in that same directory. Conversion failures are also appended to `conversion-errors.log` with per-file details. The manifest records SHA-256 hashes so a previously generated file that a user has edited is treated as unrelated and protected from replacement. The output folder contains `.imagedesk-manifest.json`, which records the files generated by the last successful ImageDesk batch. Do not delete this manifest if you want ImageDesk to distinguish its prior output from unrelated JPEG files on the next run.

## Automatic startup

Enable or disable **Launch ImageDesk when the operating system starts** in Settings > Startup behaviour. The registration is per user and does not require administrator access:

- Windows: `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`, value `ImageDesk`.
- Linux: `$XDG_CONFIG_HOME/autostart/imagedesk.desktop` or `~/.config/autostart/imagedesk.desktop`.
- macOS: `~/Library/LaunchAgents/com.imagedesk.ImageDesk.plist`.

Turn the setting off in ImageDesk to remove its entry. You can also remove the named ImageDesk entry in Windows Registry Editor, delete `imagedesk.desktop` from the XDG Autostart folder, or delete the ImageDesk plist from `~/Library/LaunchAgents`. On Windows, enable **Start minimized to the system tray** as well to receive one brief, clickable notification each time an automatic background launch starts. The separate **Automatically resume wallpaper rotation** setting controls rotation recovery. A rotation explicitly stopped before shutdown stays stopped; a paused rotation stays paused.

## Limitations and notes

- Windows is the main supported target. Build the Windows executable on Windows; wallpaper setting uses the Windows desktop API.
- Linux wallpaper support depends on the desktop environment and its command-line tools. GNOME-family desktops use `gsettings`; KDE Plasma uses `qdbus`/`qdbus6`; MATE uses its GSettings schema. Other desktop environments report a clear unsupported-environment error.
- The first frame is used for animated and multi-frame inputs. PDF/PostScript, HEIC/HEIF, SVG, camera RAW and other less common formats depend on the delegates and policy of the installed ImageMagick build. Wallpaper rotation accepts JPEG, PNG and BMP files so the selected desktop format is broadly supported by the operating systems.
- A source JPEG is decoded and re-encoded; this is not a byte-preserving copy. Quality 98 and 4:4:4 sampling are selected to limit additional visible loss.
- Source enumeration and output conflict checks run in a background scan thread; the decode/encode workload and wallpaper operation run in separate background threads.
