"""Windows screen-capture exclusion (stealth) helper using SetWindowDisplayAffinity."""

from __future__ import annotations

import ctypes
import sys
from PyQt6.QtWidgets import QWidget

WDA_NONE = 0x00000000
WDA_MONITOR = 0x00000001
WDA_EXCLUDEFROMCAPTURE = 0x00000011


def apply_stealth(widget: QWidget, enabled: bool = True) -> bool:
    """Exclude (or include) a Qt window from Windows screen capture / screen sharing.

    Uses Windows 10 2004+ / Windows 11 `SetWindowDisplayAffinity(hwnd, WDA_EXCLUDEFROMCAPTURE)`.
    Returns True if the Windows API call succeeded.
    """
    if sys.platform != "win32":
        return False

    try:
        hwnd = int(widget.winId())
        if not hwnd:
            return False
        affinity = WDA_EXCLUDEFROMCAPTURE if enabled else WDA_NONE
        user32 = ctypes.windll.user32
        user32.SetWindowDisplayAffinity.argtypes = [ctypes.c_void_p, ctypes.c_uint]
        user32.SetWindowDisplayAffinity.restype = ctypes.c_int
        result = user32.SetWindowDisplayAffinity(ctypes.c_void_p(hwnd), affinity)
        return bool(result)
    except Exception:
        return False
