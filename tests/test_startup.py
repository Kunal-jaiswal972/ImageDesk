from __future__ import annotations

import plistlib
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from imagedesk.services import startup


class StartupRegistrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.home = self.root / "User With Spaces"
        self.home.mkdir()
        self.patches = [
            mock.patch.object(startup.Path, "home", return_value=self.home),
            mock.patch.object(startup.sys, "executable", str(self.root / "Program Files" / "ImageDesk.exe")),
            mock.patch.object(startup.sys, "frozen", True, create=True),
        ]
        for patcher in self.patches:
            patcher.start()

    def tearDown(self) -> None:
        for patcher in reversed(self.patches):
            patcher.stop()
        self.temp_dir.cleanup()

    def test_linux_enable_is_detectable_idempotent_and_uses_quoted_executable(self) -> None:
        startup.enable_startup("linux")
        entry = startup.startup_entry_path("linux")
        first = entry.read_text(encoding="utf-8")
        startup.enable_startup("linux")
        self.assertEqual(entry.read_text(encoding="utf-8"), first)
        self.assertTrue(startup.is_startup_enabled("linux"))
        self.assertIn(f"Exec={startup._desktop_quote(str(self.root / 'Program Files' / 'ImageDesk.exe'))}", first)
        self.assertIn("Type=Application", first)

    def test_linux_disable_is_idempotent_and_removes_only_imagedesk_entry(self) -> None:
        startup.enable_startup("linux")
        other = self.home / ".config" / "autostart" / "other.desktop"
        other.write_text("other", encoding="utf-8")
        startup.disable_startup("linux")
        startup.disable_startup("linux")
        self.assertFalse(startup.is_startup_enabled("linux"))
        self.assertEqual(other.read_text(encoding="utf-8"), "other")

    def test_linux_does_not_replace_or_remove_an_unmanaged_entry(self) -> None:
        entry = startup.startup_entry_path("linux")
        entry.parent.mkdir(parents=True)
        entry.write_text("[Desktop Entry]\nName=Other app\n", encoding="utf-8")
        with self.assertRaises(startup.StartupRegistrationError):
            startup.enable_startup("linux")
        with self.assertRaises(startup.StartupRegistrationError):
            startup.disable_startup("linux")
        self.assertFalse(startup.is_startup_enabled("linux"))
        self.assertIn("Other app", entry.read_text(encoding="utf-8"))

    def test_macos_writes_program_arguments_as_plist_list_and_removes_it(self) -> None:
        startup.enable_startup("darwin")
        entry = startup.startup_entry_path("darwin")
        with entry.open("rb") as stream:
            plist = plistlib.load(stream)
        self.assertEqual(plist["ProgramArguments"], [str(self.root / "Program Files" / "ImageDesk.exe"), "--autostart"])
        self.assertTrue(startup.is_startup_enabled("darwin"))
        startup.disable_startup("darwin")
        startup.disable_startup("darwin")
        self.assertFalse(startup.is_startup_enabled("darwin"))

    def test_source_launch_uses_python_module_arguments(self) -> None:
        with mock.patch.object(startup.sys, "frozen", False, create=True):
            args = startup.launch_arguments()
        self.assertEqual(args, [str(self.root / "Program Files" / "ImageDesk.exe"), "-m", "imagedesk", "--autostart"])

    def test_appimage_startup_uses_persistent_package_path(self) -> None:
        appimage = self.root / "Applications" / "ImageDesk.AppImage"
        appimage.parent.mkdir()
        appimage.touch()
        with (
            mock.patch.object(startup.sys, "platform", "linux"),
            mock.patch.dict("os.environ", {"APPIMAGE": str(appimage)}),
        ):
            self.assertEqual(startup.launch_arguments(), [str(appimage.resolve()), "--autostart"])

    def test_windows_enable_uses_hkcu_run_with_windows_quoting_and_is_idempotent(self) -> None:
        values: dict[str, str] = {"Unrelated": "keep"}
        key = mock.MagicMock()
        winreg = mock.MagicMock()
        winreg.HKEY_CURRENT_USER = object()
        winreg.KEY_SET_VALUE = 2
        winreg.KEY_QUERY_VALUE = 1
        winreg.REG_SZ = 1
        winreg.OpenKey.return_value.__enter__.return_value = key

        def query(_key, name):
            if name not in values:
                raise FileNotFoundError(name)
            return values[name], winreg.REG_SZ

        def set_value(_key, name, _reserved, _kind, value):
            values[name] = value

        def delete_value(_key, name):
            try:
                del values[name]
            except KeyError as exc:
                raise FileNotFoundError(name) from exc

        winreg.QueryValueEx.side_effect = query
        winreg.SetValueEx.side_effect = set_value
        winreg.DeleteValue.side_effect = delete_value
        with mock.patch.dict("sys.modules", {"winreg": winreg}):
            startup.enable_startup("win32")
            first = values["ImageDesk"]
            startup.enable_startup("win32")
            self.assertEqual(values["ImageDesk"], first)
            self.assertEqual(
                first,
                subprocess.list2cmdline([str(self.root / "Program Files" / "ImageDesk.exe"), "--autostart"]),
            )
            self.assertTrue(startup.is_startup_enabled("win32"))
            startup.disable_startup("win32")
            startup.disable_startup("win32")
            values["ImageDesk"] = "C:\\OtherApp\\unrelated.exe"
            with self.assertRaises(startup.StartupRegistrationError):
                startup.enable_startup("win32")
            with self.assertRaises(startup.StartupRegistrationError):
                startup.disable_startup("win32")
            self.assertFalse(startup.is_startup_enabled("win32"))
        self.assertEqual(values, {"Unrelated": "keep", "ImageDesk": "C:\\OtherApp\\unrelated.exe"})

    def test_unsupported_platform_raises_clear_error(self) -> None:
        with self.assertRaises(startup.StartupRegistrationError):
            startup.enable_startup("freebsd")


if __name__ == "__main__":
    unittest.main()
