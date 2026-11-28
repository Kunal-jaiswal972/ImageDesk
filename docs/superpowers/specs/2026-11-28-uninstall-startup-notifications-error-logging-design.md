# Uninstall, startup notification, and error logging design

## Intent

Let an installed Windows user remove ImageDesk and its app-owned settings from Settings, see a single actionable notification when ImageDesk starts minimized at login, and retain handled and uncaught errors in a per-user log.

## Approach

- Windows Settings invokes the installed Inno Setup uninstaller. The uninstaller removes the installed program, ImageDesk's `%APPDATA%\ImageDesk` settings/history/logs, and its own startup registration. Before handing off, the app removes only stale `.imgdesk-stage-*` folders in the configured output folder. It leaves converted images, wallpaper sources, and unrelated temp files untouched.
- Keep startup registration idempotent. On an automatic login launch that is configured to start minimized, show one 6-second tray notification. Clicking it shows and activates the main window. Manual launches do not show this notice.
- Configure one rotating `imagedesk.log` file in the existing per-user config directory. Install Python, thread, unraisable, and Qt message hooks and log handled failures before presenting their existing UI messages. Retain `conversion-errors.log` for detailed per-file conversion results and mirror those failures into the rotating application log.

## Constraints and non-goals

- Only expose the installed-app uninstaller action when the Windows uninstaller executable is present; source runs and AppImage/DMG builds do not have a Windows uninstaller.
- Do not scan drives or recursively delete user-selected output folders. Temp cleanup is limited to ImageDesk's exact staging prefix under the currently configured output directory.
- Do not delete conversion outputs or wallpaper source files.
- Startup notification timing is best effort because the desktop notification service controls final display duration.
- Keep the log bounded with rotation and do not create a console logging handler.
