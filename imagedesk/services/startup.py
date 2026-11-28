from __future__ import annotations

import os
import plistlib
import subprocess
import sys
import tempfile
from pathlib import Path


WINDOWS_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
WINDOWS_VALUE_NAME = "ImageDesk"
LINUX_ENTRY_NAME = "imagedesk.desktop"
LINUX_OWNERSHIP_MARKER = "X-ImageDesk-Managed=true"
MACOS_AGENT_NAME = "com.imagedesk.ImageDesk.plist"
MACOS_AGENT_LABEL = "com.imagedesk.ImageDesk"


class StartupRegistrationError(RuntimeError):
    """Raised when the current user's startup registration cannot be managed."""


def _platform(platform: str | None = None) -> str:
    return sys.platform if platform is None else platform


def _supported_platform(platform: str) -> str:
    if platform == "win32":
        return "windows"
    if platform in ("darwin", "macos"):
        return "macos"
    if platform.startswith("linux"):
        return "linux"
    raise StartupRegistrationError(f"Automatic startup is not supported on {platform}.")


def startup_entry_path(platform: str | None = None) -> Path | None:
    """Return the owned per-user startup file, or None for the Windows registry."""
    os_name = _supported_platform(_platform(platform))
    home = Path.home()
    if os_name == "linux":
        config_home = Path(os.environ.get("XDG_CONFIG_HOME", home / ".config"))
        return config_home / "autostart" / LINUX_ENTRY_NAME
    if os_name == "macos":
        return home / "Library" / "LaunchAgents" / MACOS_AGENT_NAME
    return None


def is_startup_supported(platform: str | None = None) -> bool:
    try:
        _supported_platform(_platform(platform))
        return True
    except StartupRegistrationError:
        return False


def launch_arguments() -> list[str]:
    """Return a safe argv for the current installation, source or packaged."""
    executable = str(Path(sys.executable).resolve())
    if getattr(sys, "frozen", False):
        # In an AppImage, sys.executable points into a temporary mount that is
        # removed when the app exits. APPIMAGE is the durable package path.
        if sys.platform.startswith("linux") and os.environ.get("APPIMAGE"):
            executable = str(Path(os.environ["APPIMAGE"]).expanduser().resolve())
        return [executable, "--autostart"]
    return [executable, "-m", "imagedesk", "--autostart"]


def _desktop_quote(argument: str) -> str:
    """Quote one argument using the Desktop Entry Exec field escaping rules."""
    escaped = (
        argument.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("`", "\\`")
        .replace("$", "\\$")
        .replace("%", "%%")
    )
    return f'"{escaped}"'


def _write_atomic(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary: str | None = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=f".{path.name}.", delete=False) as stream:
            temporary = stream.name
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if temporary and os.path.exists(temporary):
            os.unlink(temporary)


def _enable_windows() -> None:
    try:
        import winreg

        with winreg.CreateKeyEx(
            winreg.HKEY_CURRENT_USER,
            WINDOWS_RUN_KEY,
            0,
            winreg.KEY_SET_VALUE | winreg.KEY_QUERY_VALUE,
        ) as key:
            command = subprocess.list2cmdline(launch_arguments())
            try:
                existing, _kind = winreg.QueryValueEx(key, WINDOWS_VALUE_NAME)
            except FileNotFoundError:
                existing = None
            if existing is not None and existing != command and not _is_our_windows_command(existing):
                raise StartupRegistrationError(
                    "The ImageDesk startup registry value already belongs to another command; it was left unchanged."
                )
            if existing == command:
                return
            winreg.SetValueEx(key, WINDOWS_VALUE_NAME, 0, winreg.REG_SZ, command)
    except StartupRegistrationError:
        raise
    except OSError as exc:
        raise StartupRegistrationError(f"Could not enable ImageDesk startup in the current user's registry: {exc}") from exc


def _disable_windows() -> None:
    try:
        import winreg

        try:
            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                WINDOWS_RUN_KEY,
                0,
                winreg.KEY_SET_VALUE | winreg.KEY_QUERY_VALUE,
            )
        except FileNotFoundError:
            return
        with key:
            try:
                existing, _kind = winreg.QueryValueEx(key, WINDOWS_VALUE_NAME)
            except FileNotFoundError:
                return
            if not _is_our_windows_command(existing):
                raise StartupRegistrationError(
                    "The ImageDesk startup registry value belongs to another command and was left unchanged."
                )
            try:
                winreg.DeleteValue(key, WINDOWS_VALUE_NAME)
            except FileNotFoundError:
                pass
    except StartupRegistrationError:
        raise
    except OSError as exc:
        raise StartupRegistrationError(f"Could not disable ImageDesk startup in the current user's registry: {exc}") from exc


def _is_windows_enabled() -> bool:
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            WINDOWS_RUN_KEY,
            0,
            winreg.KEY_QUERY_VALUE,
        ) as key:
            value, _kind = winreg.QueryValueEx(key, WINDOWS_VALUE_NAME)
            return isinstance(value, str) and _is_our_windows_command(value)
    except FileNotFoundError:
        return False
    except OSError as exc:
        if getattr(exc, "winerror", None) == 2:
            return False
        raise StartupRegistrationError(f"Could not check ImageDesk startup in the current user's registry: {exc}") from exc


def _is_our_windows_command(command: str) -> bool:
    lowered = command.casefold()
    return "--autostart" in lowered and (
        "imagedesk.exe" in lowered or "-m imagedesk" in lowered
    )


def _enable_linux() -> None:
    entry = startup_entry_path("linux")
    assert entry is not None
    command = " ".join(_desktop_quote(arg) for arg in launch_arguments())
    content = (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=ImageDesk\n"
        "Comment=ImageDesk wallpaper rotation and image conversion\n"
        f"Exec={command}\n"
        f"{LINUX_OWNERSHIP_MARKER}\n"
        "Terminal=false\n"
        "X-GNOME-Autostart-enabled=true\n"
    ).encode("utf-8")
    try:
        if entry.exists():
            existing = entry.read_text(encoding="utf-8")
            if LINUX_OWNERSHIP_MARKER not in existing:
                raise StartupRegistrationError(
                    f"The XDG startup entry at {entry} is not managed by ImageDesk and was left unchanged."
                )
            if existing == content.decode("utf-8"):
                return
        _write_atomic(entry, content)
        entry.chmod(0o644)
    except StartupRegistrationError:
        raise
    except (OSError, UnicodeError) as exc:
        raise StartupRegistrationError(f"Could not create the ImageDesk XDG startup entry at {entry}: {exc}") from exc


def _enable_macos() -> None:
    entry = startup_entry_path("darwin")
    assert entry is not None
    content = plistlib.dumps(
        {
            "Label": "com.imagedesk.ImageDesk",
            "ProgramArguments": launch_arguments(),
            "RunAtLoad": True,
            "KeepAlive": False,
        },
        fmt=plistlib.FMT_XML,
        sort_keys=True,
    )
    try:
        if entry.exists():
            try:
                with entry.open("rb") as stream:
                    existing = plistlib.load(stream)
            except (OSError, plistlib.InvalidFileException):
                existing = {}
            if existing.get("Label") != MACOS_AGENT_LABEL:
                raise StartupRegistrationError(
                    f"The LaunchAgent at {entry} is not managed by ImageDesk and was left unchanged."
                )
            if (
                existing.get("ProgramArguments") == launch_arguments()
                and existing.get("RunAtLoad") is True
                and existing.get("KeepAlive") is False
            ):
                return
        _write_atomic(entry, content)
        entry.chmod(0o644)
    except StartupRegistrationError:
        raise
    except OSError as exc:
        raise StartupRegistrationError(f"Could not create the ImageDesk LaunchAgent at {entry}: {exc}") from exc


def _enable_file(platform: str) -> None:
    if platform == "linux":
        _enable_linux()
    else:
        _enable_macos()


def _disable_file(platform: str) -> None:
    entry = startup_entry_path(platform)
    assert entry is not None
    try:
        if entry.exists():
            if platform == "linux":
                owned = LINUX_OWNERSHIP_MARKER in entry.read_text(encoding="utf-8")
            else:
                with entry.open("rb") as stream:
                    owned = plistlib.load(stream).get("Label") == MACOS_AGENT_LABEL
            if not owned:
                raise StartupRegistrationError(
                    f"The startup entry at {entry} is not managed by ImageDesk and was left unchanged."
                )
        entry.unlink(missing_ok=True)
    except StartupRegistrationError:
        raise
    except (OSError, UnicodeError, plistlib.InvalidFileException) as exc:
        description = "XDG startup entry" if platform == "linux" else "LaunchAgent"
        raise StartupRegistrationError(f"Could not remove the ImageDesk {description} at {entry}: {exc}") from exc


def is_startup_enabled(platform: str | None = None) -> bool:
    """Detect ImageDesk's own per-user startup registration."""
    os_name = _supported_platform(_platform(platform))
    if os_name == "windows":
        return _is_windows_enabled()
    entry = startup_entry_path(platform)
    if not entry or not entry.is_file():
        return False
    try:
        if os_name == "linux":
            return LINUX_OWNERSHIP_MARKER in entry.read_text(encoding="utf-8")
        with entry.open("rb") as stream:
            return plistlib.load(stream).get("Label") == MACOS_AGENT_LABEL
    except (OSError, UnicodeError, plistlib.InvalidFileException):
        return False


def enable_startup(platform: str | None = None) -> None:
    """Create or refresh ImageDesk's one per-user startup registration."""
    os_name = _supported_platform(_platform(platform))
    if os_name == "windows":
        _enable_windows()
    else:
        _enable_file(os_name)


def disable_startup(platform: str | None = None) -> None:
    """Remove only ImageDesk's own per-user startup registration."""
    os_name = _supported_platform(_platform(platform))
    if os_name == "windows":
        _disable_windows()
    else:
        _disable_file(os_name)
