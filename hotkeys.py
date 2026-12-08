"""Native Windows global keyboard hook (WH_KEYBOARD_LL) for PyQt6.

Supports a clean single Ctrl tap (without breaking Ctrl+C / Ctrl+V / etc.)
as well as Ctrl+Shift+A / H / C without conflicting with system hotkeys.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes
import sys
import time

from PyQt6.QtCore import QObject, QTimer, pyqtSignal

WH_KEYBOARD_LL = 13
WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
WM_SYSKEYDOWN = 0x0104
WM_SYSKEYUP = 0x0105

VK_LCONTROL = 0xA2
VK_RCONTROL = 0xA3
VK_LSHIFT = 0xA0
VK_RSHIFT = 0xA1
VK_A = 0x41
VK_B = 0x42
VK_C = 0x43
VK_H = 0x48

HOTKEY_CAPTURE_FULL = 1
HOTKEY_CAPTURE_REGION = 2
HOTKEY_TOGGLE_VISIBLE = 3
HOTKEY_COPY_ANSWER = 4
HOTKEY_CLIPBOARD_SOLVE = 5

LRESULT = ctypes.c_ssize_t
WPARAM = ctypes.c_size_t
LPARAM = ctypes.c_ssize_t


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("vkCode", ctypes.wintypes.DWORD),
        ("scanCode", ctypes.wintypes.DWORD),
        ("flags", ctypes.wintypes.DWORD),
        ("time", ctypes.wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, WPARAM, LPARAM)


class GlobalHotkeyManager(QObject):
    """Low-level Windows keyboard hook integrated with Qt's main event loop."""

    hotkey_pressed = pyqtSignal(int)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._hook_handle: int | None = None
        self._hook_proc = None
        self._user32 = None

        self._ctrl_down = False
        self._shift_down = False
        self._ctrl_other_key = False
        self._ctrl_down_time = 0.0
        self._fired_combos: set[int] = set()
        self._last_full_trigger = 0.0
        self.full_capture_enabled = True

    def register_defaults(self) -> bool:
        if sys.platform != "win32":
            return False

        user32 = ctypes.WinDLL("user32", use_last_error=True)
        user32.SetWindowsHookExW.argtypes = [
            ctypes.c_int,
            HOOKPROC,
            ctypes.c_void_p,
            ctypes.wintypes.DWORD,
        ]
        user32.SetWindowsHookExW.restype = ctypes.c_void_p
        user32.CallNextHookEx.argtypes = [
            ctypes.c_void_p,
            ctypes.c_int,
            WPARAM,
            LPARAM,
        ]
        user32.CallNextHookEx.restype = LRESULT
        user32.UnhookWindowsHookEx.argtypes = [ctypes.c_void_p]
        user32.UnhookWindowsHookEx.restype = ctypes.wintypes.BOOL

        self._user32 = user32
        self._hook_proc = HOOKPROC(self._low_level_handler)
        handle = user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._hook_proc, None, 0)
        if not handle:
            return False
        self._hook_handle = handle
        return True

    def unregister_all(self) -> None:
        if self._hook_handle and self._user32 is not None:
            self._user32.UnhookWindowsHookEx(self._hook_handle)
            self._hook_handle = None

    def _emit_async(self, hk_id: int) -> None:
        QTimer.singleShot(0, lambda hid=hk_id: self.hotkey_pressed.emit(hid))

    def _low_level_handler(self, nCode: int, wParam: int, lParam: int) -> int:
        if nCode >= 0 and lParam:
            kb = ctypes.cast(lParam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
            vk = int(kb.vkCode)

            if wParam in (WM_KEYDOWN, WM_SYSKEYDOWN):
                if vk in (VK_LCONTROL, VK_RCONTROL):
                    if not self._ctrl_down:
                        self._ctrl_down = True
                        self._ctrl_other_key = False
                        self._ctrl_down_time = time.monotonic()
                elif vk in (VK_LSHIFT, VK_RSHIFT):
                    self._shift_down = True
                    if self._ctrl_down:
                        self._ctrl_other_key = True
                else:
                    if self._ctrl_down:
                        self._ctrl_other_key = True
                        if self._shift_down and vk not in self._fired_combos:
                            if vk == VK_A:
                                self._fired_combos.add(vk)
                                self._emit_async(HOTKEY_CAPTURE_REGION)
                            elif vk == VK_B:
                                self._fired_combos.add(vk)
                                self._emit_async(HOTKEY_CLIPBOARD_SOLVE)
                            elif vk == VK_H:
                                self._fired_combos.add(vk)
                                self._emit_async(HOTKEY_TOGGLE_VISIBLE)
                            elif vk == VK_C:
                                self._fired_combos.add(vk)
                                self._emit_async(HOTKEY_COPY_ANSWER)

            elif wParam in (WM_KEYUP, WM_SYSKEYUP):
                if vk in (VK_LCONTROL, VK_RCONTROL):
                    now = time.monotonic()
                    elapsed = now - self._ctrl_down_time
                    # Trigger full capture on a clean, short Ctrl tap (when enabled)
                    if (
                        self.full_capture_enabled
                        and self._ctrl_down
                        and not self._ctrl_other_key
                        and elapsed <= 0.45
                        and (now - self._last_full_trigger) > 0.6
                    ):
                        self._last_full_trigger = now
                        self._emit_async(HOTKEY_CAPTURE_FULL)
                    self._ctrl_down = False
                    self._ctrl_other_key = False
                elif vk in (VK_LSHIFT, VK_RSHIFT):
                    self._shift_down = False
                else:
                    self._fired_combos.discard(vk)

        return self._user32.CallNextHookEx(None, nCode, wParam, lParam)
