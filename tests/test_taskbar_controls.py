from __future__ import annotations

import ctypes
from unittest import mock

from PySide6.QtCore import QByteArray
from PySide6.QtWidgets import QWidget
import shiboken6

from tests.qt_test_case import QtTestCase
from imagedesk.ui.taskbar import (
    NEXT_BUTTON_ID,
    PREVIOUS_BUTTON_ID,
    THBN_CLICKED,
    THUMBBAR_ADD_BUTTONS_SLOT,
    THUMBBAR_UPDATE_BUTTONS_SLOT,
    PAUSE_RESUME_BUTTON_ID,
    WINDOW_MESSAGE,
    ThumbnailToolbarController,
)
from imagedesk.ui.tray import SystemTrayController


class TaskbarAndTrayControlTests(QtTestCase):
    def test_taskbar_controller_is_safely_inactive_off_windows(self) -> None:
        parent = QWidget()
        controller = ThumbnailToolbarController(parent)
        with mock.patch("imagedesk.ui.taskbar.sys.platform", "linux"):
            self.assertFalse(controller.initialize())
        controller.update_state(
            paused=True,
            rotation_enabled=True,
            previous_available=True,
            next_available=True,
        )
        controller.cleanup()
        parent.deleteLater()

    def test_tray_controller_exposes_shared_control_actions(self) -> None:
        parent = QWidget()
        controller = SystemTrayController(parent)
        if controller.icon is not None:
            self.assertIsNotNone(controller.previous_action)
            self.assertIsNotNone(controller.rotation_action)
            self.assertIsNotNone(controller.next_action)
        parent.deleteLater()

    def test_taskbar_buttons_are_added_after_shell_creates_the_taskbar_button(self) -> None:
        parent = QWidget()
        parent.show()
        self.app.processEvents()
        controller = ThumbnailToolbarController(parent)
        hwnd = 0x1234
        controller._window_hwnd = hwnd
        controller._taskbar = ctypes.c_void_p(1)
        controller._taskbar_button_created_message = 0xC101
        controller._icons = {
            name: ctypes.c_void_p(1)
            for name in ("previous", "pause", "resume", "next")
        }
        controller.update_state(
            paused=False,
            rotation_enabled=True,
            previous_available=True,
            next_available=True,
        )
        message = WINDOW_MESSAGE(hwnd, controller._taskbar_button_created_message, 0, 0, 0, 0, 0)
        with mock.patch.object(controller, "_call_thumbbar", return_value=True) as call:
            consumed, _ = controller.nativeEventFilter(
                QByteArray(b"windows_generic_MSG"),
                shiboken6.Shiboken.VoidPtr(ctypes.addressof(message)),
                0,
            )

        self.assertFalse(consumed)
        self.assertEqual(call.call_args_list[0].args[:3], (THUMBBAR_ADD_BUTTONS_SLOT, hwnd, 3))
        self.assertEqual(call.call_args_list[1].args[:3], (THUMBBAR_UPDATE_BUTTONS_SLOT, hwnd, 3))
        buttons = call.call_args_list[0].args[3]
        self.assertEqual(buttons[0].iId, PREVIOUS_BUTTON_ID)
        self.assertEqual(buttons[0].szTip, "Previous wallpaper")
        self.assertEqual(buttons[0].hIcon, 1)
        controller._taskbar = ctypes.c_void_p()
        parent.deleteLater()

    def test_taskbar_buttons_are_readded_when_window_is_restored(self) -> None:
        parent = QWidget()
        parent.show()
        controller = ThumbnailToolbarController(parent)
        hwnd = 0x1234
        controller._window_hwnd = hwnd
        controller._toolbar_hwnd = hwnd
        controller._taskbar = ctypes.c_void_p(1)
        controller._icons = {
            name: ctypes.c_void_p(1)
            for name in ("previous", "pause", "resume", "next")
        }
        controller.window_hidden()

        with mock.patch.object(controller, "initialize", return_value=True), \
                mock.patch.object(controller, "_call_thumbbar", return_value=True) as call, \
                mock.patch("imagedesk.ui.taskbar.QTimer.singleShot") as schedule:
            controller.window_shown()
            schedule.assert_called_once()
            self.assertEqual(schedule.call_args.args[0], 100)
            schedule.call_args.args[1]()

        self.assertIn(
            (THUMBBAR_ADD_BUTTONS_SLOT, hwnd, 3),
            [entry.args[:3] for entry in call.call_args_list],
        )
        self.assertEqual(controller._toolbar_hwnd, hwnd)
        self.assertFalse(controller._toolbar_restore_pending)
        controller._taskbar = ctypes.c_void_p()
        parent.deleteLater()

    def test_taskbar_toolbar_restore_retries_when_windows_rejects_first_add(self) -> None:
        parent = QWidget()
        parent.show()
        controller = ThumbnailToolbarController(parent)
        hwnd = 0x1234
        controller._window_hwnd = hwnd
        controller._toolbar_hwnd = hwnd
        controller._taskbar = ctypes.c_void_p(1)
        controller._icons = {
            name: ctypes.c_void_p(1)
            for name in ("previous", "pause", "resume", "next")
        }
        controller.window_hidden()
        callbacks = []

        def schedule(_delay: int, callback) -> None:
            callbacks.append(callback)

        with mock.patch.object(controller, "initialize", return_value=True), \
                mock.patch.object(controller, "_call_thumbbar", side_effect=[False, True, True]), \
                mock.patch("imagedesk.ui.taskbar.QTimer.singleShot", side_effect=schedule):
            controller.window_shown()
            callbacks.pop(0)()
            self.assertTrue(controller._toolbar_restore_pending)
            callbacks.pop(0)()

        self.assertFalse(controller._toolbar_restore_pending)
        self.assertEqual(controller._toolbar_hwnd, hwnd)
        controller._taskbar = ctypes.c_void_p()
        parent.deleteLater()

    def test_tray_restore_refreshes_existing_toolbar_then_readds_if_missing(self) -> None:
        parent = QWidget()
        parent.show()
        controller = ThumbnailToolbarController(parent)
        hwnd = 0x1234
        controller._window_hwnd = hwnd
        controller._toolbar_hwnd = hwnd
        controller._taskbar = ctypes.c_void_p(1)
        controller._icons = {
            name: ctypes.c_void_p(1)
            for name in ("previous", "pause", "resume", "next")
        }

        with mock.patch.object(controller, "initialize", return_value=True), \
                mock.patch.object(controller, "_call_thumbbar", side_effect=[False, True, True]) as call, \
                mock.patch("imagedesk.ui.taskbar.QTimer.singleShot") as schedule:
            controller.window_shown(force_restore=True)
            schedule.assert_called_once()
            schedule.call_args.args[1]()

        self.assertEqual(
            [entry.args[0] for entry in call.call_args_list],
            [
                THUMBBAR_UPDATE_BUTTONS_SLOT,
                THUMBBAR_ADD_BUTTONS_SLOT,
                THUMBBAR_UPDATE_BUTTONS_SLOT,
            ],
        )
        self.assertEqual(controller._toolbar_hwnd, hwnd)
        self.assertFalse(controller._toolbar_restore_pending)
        controller._taskbar = ctypes.c_void_p()
        parent.deleteLater()

    def test_taskbar_command_dispatches_only_thumbnail_button_clicks(self) -> None:
        parent = QWidget()
        controller = ThumbnailToolbarController(parent)
        hwnd = 0x4321
        controller._window_hwnd = hwnd
        controller._taskbar_button_created_message = 0xC101
        received: list[str] = []
        controller.previous_requested.connect(lambda: received.append("previous"))
        controller.toggle_rotation_requested.connect(lambda: received.append("toggle"))
        controller.next_requested.connect(lambda: received.append("next"))

        for button_id, expected in (
            (PREVIOUS_BUTTON_ID, "previous"),
            (PAUSE_RESUME_BUTTON_ID, "toggle"),
            (NEXT_BUTTON_ID, "next"),
        ):
            message = WINDOW_MESSAGE(
                hwnd,
                0x0111,
                (THBN_CLICKED << 16) | button_id,
                0,
                0,
                0,
                0,
            )
            consumed, _ = controller.nativeEventFilter(
                b"windows_generic_MSG",
                shiboken6.Shiboken.VoidPtr(ctypes.addressof(message)),
                0,
            )
            self.assertTrue(consumed)
            self.assertEqual(received[-1], expected)

        unrelated = WINDOW_MESSAGE(hwnd, 0x0111, 0x00010001, 0, 0, 0, 0)
        consumed, _ = controller.nativeEventFilter(
            b"windows_generic_MSG",
            ctypes.addressof(unrelated),
            0,
        )
        self.assertFalse(consumed)
        parent.deleteLater()
