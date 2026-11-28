from __future__ import annotations

import ctypes
import logging
from ctypes import (
    POINTER,
    Structure,
    c_int,
    c_int32,
    c_size_t,
    c_ssize_t,
    c_ubyte,
    c_uint,
    c_ushort,
    c_void_p,
    c_wchar,
    c_wchar_p,
)
from pathlib import Path
import sys

from PySide6.QtCore import QAbstractNativeEventFilter, QByteArray, QObject, QTimer, Signal
from PySide6.QtWidgets import QApplication, QWidget

from imagedesk.services.logging import log_error, log_exception


HRESULT = c_int32
COM_METHOD = getattr(ctypes, "WINFUNCTYPE", ctypes.CFUNCTYPE)

WM_COMMAND = 0x0111
THBN_CLICKED = 0x1800
THB_ICON = 0x2
THB_TOOLTIP = 0x4
THB_FLAGS = 0x8
THBF_ENABLED = 0x0
THBF_DISABLED = 0x1

PREVIOUS_BUTTON_ID = 101
PAUSE_RESUME_BUTTON_ID = 102
NEXT_BUTTON_ID = 103

THUMBBAR_ADD_BUTTONS_SLOT = 15
THUMBBAR_UPDATE_BUTTONS_SLOT = 16
RPC_E_CHANGED_MODE = -2147417850


class GUID(Structure):
    _fields_ = [
        ("Data1", c_uint),
        ("Data2", c_ushort),
        ("Data3", c_ushort),
        ("Data4", c_ubyte * 8),
    ]


class THUMBBUTTON(Structure):
    _fields_ = [
        ("dwMask", c_uint),
        ("iId", c_uint),
        ("dwBitmap", c_uint),
        ("hIcon", c_void_p),
        ("szTip", c_wchar * 260),
        ("dwFlags", c_uint),
    ]


class WINDOW_MESSAGE(Structure):
    _fields_ = [
        ("hwnd", c_void_p),
        ("message", c_uint),
        ("wParam", c_size_t),
        ("lParam", c_ssize_t),
        ("time", c_uint),
        ("pt_x", c_int),
        ("pt_y", c_int),
    ]


class _TaskbarNativeEventFilter(QAbstractNativeEventFilter):
    def __init__(self, controller: ThumbnailToolbarController) -> None:
        super().__init__()
        self._controller = controller

    def nativeEventFilter(self, event_type, message):  # noqa: N802 - Qt API name
        return self._controller.nativeEventFilter(event_type, message, 0)


class ThumbnailToolbarController(QObject):
    previous_requested = Signal()
    toggle_rotation_requested = Signal()
    next_requested = Signal()

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.parent = parent
        self._taskbar = c_void_p()
        self._icons: dict[str, c_void_p] = {}
        self._window_hwnd: int | None = None
        self._toolbar_hwnd: int | None = None
        self._toolbar_restore_pending = False
        self._toolbar_restore_scheduled = False
        self._toolbar_restore_attempts = 0
        self._taskbar_button_created_message = 0
        self._native_filter_installed = False
        self._native_filter: _TaskbarNativeEventFilter | None = None
        self._com_initialized = False
        self._com_ready = False
        self._native_event_logged = False
        self._state = {
            "paused": False,
            "rotation_enabled": False,
            "previous_available": False,
            "next_available": False,
        }
        parent.destroyed.connect(self.cleanup)

    def initialize(self) -> bool:
        if sys.platform != "win32":
            return False
        if not self.prepare():
            return False
        hwnd = int(self.parent.winId()) if hasattr(self.parent, "winId") else 0
        if not hwnd:
            return False
        if self._window_hwnd != hwnd:
            self._window_hwnd = hwnd
            self._toolbar_hwnd = None
        if not self._taskbar and not self._create_taskbar():
            return False
        return True

    def prepare(self) -> bool:
        if sys.platform != "win32":
            return False
        if not self._taskbar_button_created_message:
            register_message = ctypes.windll.user32.RegisterWindowMessageW
            register_message.argtypes = [c_wchar_p]
            register_message.restype = c_uint
            self._taskbar_button_created_message = register_message("TaskbarButtonCreated")
            if not self._taskbar_button_created_message:
                log_error(
                    "Could not register the Windows taskbar button notification",
                    f"Win32 error {ctypes.get_last_error()}",
                )
                return False

        if not self._native_filter_installed:
            app = QApplication.instance()
            if app:
                self._native_filter = _TaskbarNativeEventFilter(self)
                app.installNativeEventFilter(self._native_filter)
                self._native_filter_installed = True
                logging.getLogger("imagedesk").info("Installed native taskbar event filter")
        return self._native_filter_installed

    def update_state(
        self,
        *,
        paused: bool,
        rotation_enabled: bool,
        previous_available: bool,
        next_available: bool,
    ) -> None:
        self._state = {
            "paused": paused,
            "rotation_enabled": rotation_enabled,
            "previous_available": previous_available,
            "next_available": next_available,
        }
        if self._toolbar_hwnd is not None:
            self._update_buttons()

    def window_hidden(self) -> None:
        if self._toolbar_hwnd is not None:
            self._toolbar_hwnd = None
            self._toolbar_restore_pending = True
            self._toolbar_restore_attempts = 0

    def window_shown(self, *, force_restore: bool = False) -> None:
        if force_restore and self._window_hwnd is not None:
            self._toolbar_restore_pending = True
            self._toolbar_restore_attempts = 0
        if self._toolbar_restore_pending and not self._toolbar_restore_scheduled:
            self._toolbar_restore_scheduled = True
            QTimer.singleShot(100, self._restore_toolbar)

    def _restore_toolbar(self) -> None:
        self._toolbar_restore_scheduled = False
        if not self._toolbar_restore_pending or not self.parent.isVisible():
            return
        self._toolbar_restore_attempts += 1
        if self.initialize():
            if self._toolbar_hwnd == self._window_hwnd:
                if self._update_buttons():
                    self._toolbar_restore_pending = False
                else:
                    self._toolbar_hwnd = None
            if self._toolbar_hwnd != self._window_hwnd:
                self._add_buttons()
            if self._toolbar_hwnd == self._window_hwnd:
                self._toolbar_restore_pending = False
        if self._toolbar_restore_pending and self._toolbar_restore_attempts < 5:
            self._toolbar_restore_scheduled = True
            QTimer.singleShot(100, self._restore_toolbar)

    def cleanup(self) -> None:
        if self._taskbar:
            try:
                vtable = ctypes.cast(self._taskbar, POINTER(POINTER(c_void_p))).contents
                release = COM_METHOD(c_uint, c_void_p)(vtable[2])
                release(self._taskbar)
            except Exception as exc:
                log_exception("Could not release the Windows taskbar interface", exc)
            self._taskbar = c_void_p()

        for icon in self._icons.values():
            if icon:
                try:
                    destroy_icon = ctypes.windll.user32.DestroyIcon
                    destroy_icon.argtypes = [c_void_p]
                    destroy_icon.restype = c_int
                    destroy_icon(icon)
                except Exception as exc:
                    log_exception("Could not release a Windows taskbar icon", exc)
        self._icons.clear()

        if self._native_filter_installed:
            app = QApplication.instance()
            if app and self._native_filter:
                app.removeNativeEventFilter(self._native_filter)
            self._native_filter_installed = False
            self._native_filter = None
        if self._com_initialized:
            ctypes.windll.ole32.CoUninitialize()
            self._com_initialized = False
        self._com_ready = False
        self._window_hwnd = None
        self._toolbar_hwnd = None
        self._toolbar_restore_pending = False
        self._toolbar_restore_scheduled = False
        self._toolbar_restore_attempts = 0

    def nativeEventFilter(self, event_type, message, result):  # noqa: N802 - Qt API name
        if not self._native_event_logged:
            logging.getLogger("imagedesk").info(
                "Native taskbar filter received event type %r", event_type
            )
            self._native_event_logged = True
        if isinstance(event_type, QByteArray):
            event_type = bytes(event_type)
        elif isinstance(event_type, str):
            event_type = event_type.encode()
        if event_type not in (b"windows_generic_MSG", b"windows_dispatcher_MSG") or message is None:
            return False, result
        try:
            message_address = message.value if isinstance(message, c_void_p) else int(message)
            if not message_address:
                return False, result
            msg = ctypes.cast(message_address, POINTER(WINDOW_MESSAGE)).contents
            if (
                self._taskbar_button_created_message
                and msg.message == self._taskbar_button_created_message
            ):
                if self._window_hwnd is None:
                    self._window_hwnd = int(self.parent.winId())
                logging.getLogger("imagedesk").info(
                    "TaskbarButtonCreated received for HWND 0x%X (ImageDesk HWND 0x%X)",
                    msg.hwnd or 0,
                    self._window_hwnd or 0,
                )
                if msg.hwnd != self._window_hwnd:
                    return False, result
                self._add_buttons()
                return False, result

            if msg.message != WM_COMMAND or msg.hwnd != self._window_hwnd:
                return False, result
            command = int(msg.wParam)
            if (command >> 16) & 0xFFFF != THBN_CLICKED:
                return False, result
            button_id = command & 0xFFFF
            if button_id == PREVIOUS_BUTTON_ID:
                self.previous_requested.emit()
            elif button_id == PAUSE_RESUME_BUTTON_ID:
                self.toggle_rotation_requested.emit()
            elif button_id == NEXT_BUTTON_ID:
                self.next_requested.emit()
            else:
                return False, result
            return True, result
        except Exception as exc:
            log_exception("Could not process a Windows taskbar message", exc)
            return False, result

    def _create_taskbar(self) -> bool:
        try:
            ole32 = ctypes.windll.ole32
            if not self._com_ready:
                ole32.CoInitializeEx.argtypes = [c_void_p, c_uint]
                ole32.CoInitializeEx.restype = HRESULT
                init_hr = ole32.CoInitializeEx(None, 0)
                if init_hr == RPC_E_CHANGED_MODE:
                    self._com_ready = True
                elif init_hr < 0:
                    log_error(
                        "Could not initialize COM for the Windows taskbar",
                        f"HRESULT 0x{init_hr & 0xFFFFFFFF:08X}",
                    )
                    return False
                else:
                    self._com_initialized = True
                    self._com_ready = True

            clsid = self._guid("56FDF344-FD6D-11d0-958A-006097C9A090")
            iid = self._guid("ea1afb91-9e28-4b86-90e9-9e9f8a5eefaf")
            ole32.CoCreateInstance.argtypes = [
                POINTER(GUID),
                c_void_p,
                c_uint,
                POINTER(GUID),
                POINTER(c_void_p),
            ]
            ole32.CoCreateInstance.restype = HRESULT
            pointer = c_void_p()
            hr = ole32.CoCreateInstance(
                ctypes.byref(clsid),
                None,
                1,
                ctypes.byref(iid),
                ctypes.byref(pointer),
            )
            if hr < 0:
                log_error(
                    "Could not create the Windows taskbar interface",
                    f"HRESULT 0x{hr & 0xFFFFFFFF:08X}",
                )
                return False

            self._taskbar = pointer
            vtable = ctypes.cast(pointer, POINTER(POINTER(c_void_p))).contents
            hr_init = COM_METHOD(HRESULT, c_void_p)(vtable[3])(pointer)
            if hr_init < 0:
                log_error(
                    "Could not initialize the Windows taskbar interface",
                    f"HRESULT 0x{hr_init & 0xFFFFFFFF:08X}",
                )
                self._release_taskbar()
                return False
            return True
        except Exception as exc:
            log_exception("Could not initialize Windows taskbar controls", exc)
            return False

    def _add_buttons(self) -> None:
        hwnd = self._window_hwnd
        if not hwnd or not self._taskbar:
            return
        if self._toolbar_hwnd == hwnd:
            self._update_buttons()
            return

        if not self._icons:
            self._icons = {
                name: self._load_icon(f"{name}.ico")
                for name in ("previous", "pause", "resume", "next")
            }
        if any(not icon for icon in self._icons.values()):
            log_error("Could not add Windows taskbar controls", "One or more toolbar icons could not be loaded.")
            return

        buttons = self._make_buttons()
        array = (THUMBBUTTON * len(buttons))(*buttons)
        if self._call_thumbbar(THUMBBAR_ADD_BUTTONS_SLOT, hwnd, len(buttons), array):
            self._toolbar_hwnd = hwnd
            logging.getLogger("imagedesk").info(
                "Added three taskbar thumbnail controls to HWND 0x%X", hwnd
            )
            self._update_buttons()

    def _update_buttons(self) -> bool:
        hwnd = self._toolbar_hwnd
        if not hwnd or not self._taskbar:
            return False
        buttons = self._make_buttons()
        array = (THUMBBUTTON * len(buttons))(*buttons)
        return self._call_thumbbar(THUMBBAR_UPDATE_BUTTONS_SLOT, hwnd, len(buttons), array)

    def _make_buttons(self) -> tuple[THUMBBUTTON, ...]:
        state = self._state
        paused = bool(state["paused"])
        rotation_enabled = bool(state["rotation_enabled"])
        return (
            self._make_button(
                PREVIOUS_BUTTON_ID,
                "Previous wallpaper",
                self._icons.get("previous"),
                THBF_ENABLED if state["previous_available"] else THBF_DISABLED,
            ),
            self._make_button(
                PAUSE_RESUME_BUTTON_ID,
                "Resume wallpaper rotation" if paused else "Pause wallpaper rotation",
                self._icons.get("resume" if paused else "pause"),
                THBF_ENABLED if rotation_enabled else THBF_DISABLED,
            ),
            self._make_button(
                NEXT_BUTTON_ID,
                "Next wallpaper",
                self._icons.get("next"),
                THBF_ENABLED if state["next_available"] else THBF_DISABLED,
            ),
        )

    @staticmethod
    def _make_button(
        button_id: int,
        tooltip: str,
        icon: c_void_p | None,
        flags: int,
    ) -> THUMBBUTTON:
        button = THUMBBUTTON()
        button.dwMask = THB_ICON | THB_TOOLTIP | THB_FLAGS
        button.iId = button_id
        button.dwBitmap = 0
        button.hIcon = icon
        button.szTip = tooltip
        button.dwFlags = flags
        return button

    def _call_thumbbar(self, slot: int, hwnd: int, count: int, buttons) -> bool:
        try:
            vtable = ctypes.cast(self._taskbar, POINTER(POINTER(c_void_p))).contents
            method = COM_METHOD(
                HRESULT,
                c_void_p,
                c_void_p,
                c_uint,
                POINTER(THUMBBUTTON),
            )(vtable[slot])
            hr = method(self._taskbar, hwnd, count, buttons)
            if hr < 0:
                log_error(
                    "Windows rejected a taskbar thumbnail toolbar request",
                    f"Vtable slot {slot} returned HRESULT 0x{hr & 0xFFFFFFFF:08X}",
                )
                return False
            return True
        except Exception as exc:
            log_exception("Could not call the Windows thumbnail toolbar API", exc)
            return False

    def _load_icon(self, name: str) -> c_void_p:
        root = Path(__file__).resolve().parents[2]
        if getattr(sys, "frozen", False):
            root = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
            icon_path = root / "assets" / name
        else:
            icon_path = root / "packaging" / "assets" / name
        try:
            if not icon_path.is_file():
                log_error("Could not load a Windows taskbar icon", f"Icon file not found: {icon_path}")
                return c_void_p()
            load_image = ctypes.windll.user32.LoadImageW
            load_image.argtypes = [c_void_p, c_wchar_p, c_uint, c_int, c_int, c_uint]
            load_image.restype = c_void_p
            icon = load_image(None, str(icon_path), 1, 16, 16, 0x10)
            if not icon:
                log_error(
                    "Could not load a Windows taskbar icon",
                    f"LoadImageW failed for {icon_path} (Win32 error {ctypes.get_last_error()})",
                )
                return c_void_p()
            return c_void_p(icon)
        except Exception as exc:
            log_exception(f"Could not load Windows taskbar icon {icon_path}", exc)
            return c_void_p()

    def _release_taskbar(self) -> None:
        if not self._taskbar:
            return
        try:
            vtable = ctypes.cast(self._taskbar, POINTER(POINTER(c_void_p))).contents
            release = COM_METHOD(c_uint, c_void_p)(vtable[2])
            release(self._taskbar)
        except Exception as exc:
            log_exception("Could not release the Windows taskbar interface", exc)
        self._taskbar = c_void_p()

    @staticmethod
    def _guid(text: str) -> GUID:
        result = GUID()
        iid_from_string = ctypes.windll.ole32.IIDFromString
        iid_from_string.argtypes = [c_wchar_p, POINTER(GUID)]
        iid_from_string.restype = HRESULT
        hr = iid_from_string(f"{{{text}}}", ctypes.byref(result))
        if hr < 0:
            raise OSError(f"IIDFromString failed with HRESULT 0x{hr & 0xFFFFFFFF:08X}")
        return result
