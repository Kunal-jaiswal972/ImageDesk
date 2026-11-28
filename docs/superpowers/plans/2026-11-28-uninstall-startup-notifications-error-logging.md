# Uninstall, Startup Notification, and Error Logging Implementation Plan

> **For agentic workers:** Implement natively in this session, task by task.

**Goal:** Add a Settings uninstaller for installed Windows builds, one clickable background-start notification per login launch, and a single rotating log for application errors.

**Architecture:** The Windows app launches its adjacent Inno uninstaller after confirmation; Inno removes installed files, per-user app data, and its owned startup registration. Qt tray notifications handle background startup and message clicks. A file-only logger with global exception hooks and explicit logging at handled failure sites writes under the existing per-user config directory.

**Tech Stack:** PySide6, Python `logging.handlers.RotatingFileHandler`, Inno Setup 6, Windows AppData/Run registry.

**Spec:** `docs/superpowers/specs/2026-11-28-uninstall-startup-notifications-error-logging-design.md`

## Global Constraints

- Do not delete converted image output or wallpaper source folders.
- Only delete stale `.imgdesk-stage-*` directories under the configured output directory.
- Do not add a console log handler.
- Startup message is emitted once only for an automatic launch configured to start minimized.
- Preserve normal upgrade behavior; app data is deleted on explicit uninstall.

## Review Focus

- Source or non-Windows package has no Windows uninstaller: action is hidden or disabled with clear state.
- User cancels uninstall: app remains running and no files are removed.
- Path with spaces in install and output directories remains correctly handled.
- Notification click restores a hidden/minimized window and repeated manual launches do not show a startup notice.
- Log directory is unavailable or malformed settings exist: app startup remains usable and errors are routed to a fallback file or recorded safely.

---

### Task 1: Settings uninstaller and scoped cleanup

**Files:** Modify `packaging/windows/installer.iss`, `imagedesk/ui/pages/settings_page.py`, `imagedesk/ui/main_window/settings.py`, `imagedesk/ui/main_window/window.py`; create `imagedesk/services/uninstall.py`.

- [ ] Remove `%APPDATA%\ImageDesk` during actual uninstall while keeping upgrades unchanged.
- [ ] Add a confirmed Settings action that launches the adjacent Inno uninstaller and exits the app cleanly.
- [ ] Remove stale ImageDesk staging directories only from the configured output directory.

### Task 2: Startup notification

**Files:** Modify `imagedesk/ui/tray.py`, `imagedesk/application.py`, and `imagedesk/ui/main_window/lifecycle.py`.

- [ ] Add a message-click signal connected to window activation.
- [ ] Show one 6-second notification on automatic minimized startup only.

### Task 3: Unified rotating logger

**Files:** Modify `imagedesk/services/logging.py`, `imagedesk/application.py`, error handling in services, workers, and UI mixins; update activity log links.

- [ ] Configure a bounded per-user rotating log without a console handler.
- [ ] Capture uncaught main-thread, worker-thread, unraisable, and Qt errors.
- [ ] Log handled operational failures before UI feedback while retaining detailed conversion logs.

### Task 4: Validation

**Files:** Add focused tests under `tests/`.

- [ ] Verify log file output, exception hook output, tray notification click, notification gating, cleanup scope, and uninstaller command quoting.
- [ ] Run the existing suite and rebuild the Windows installer when tooling is available.
