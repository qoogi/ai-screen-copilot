"""Entry point for Screen Assistant."""

from __future__ import annotations

import sys

from PyQt6.QtGui import QAction, QColor, QIcon, QPainter, QPixmap
from PyQt6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from config import load_config
from i18n import tr
from hotkeys import (
    HOTKEY_CAPTURE_FULL,
    HOTKEY_CAPTURE_REGION,
    HOTKEY_CLIPBOARD_SOLVE,
    HOTKEY_COPY_ANSWER,
    HOTKEY_TOGGLE_VISIBLE,
    GlobalHotkeyManager,
)
from ui_overlay import OverlayWindow


def create_tray_icon() -> QIcon:
    """Create a minimal programmatic icon so no external .ico file is required."""
    pixmap = QPixmap(64, 64)
    pixmap.fill(QColor(0, 0, 0, 0))
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QColor(31, 111, 235))
    painter.setPen(QColor(88, 166, 255))
    painter.drawRoundedRect(6, 6, 52, 52, 14, 14)
    painter.setPen(QColor(255, 255, 255))
    font = painter.font()
    font.setBold(True)
    font.setPointSize(26)
    painter.setFont(font)
    painter.drawText(pixmap.rect(), 0x0084, "A")  # AlignCenter
    painter.end()
    return QIcon(pixmap)


def main() -> int:
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName("Screen Assistant")

    config = load_config()
    window = OverlayWindow(config)

    # Register native Windows global keyboard hook
    hotkeys = GlobalHotkeyManager(app)
    hotkeys.full_capture_enabled = not (config.kb_mode and config.disable_ctrl_tap_in_kb)
    hotkeys.register_defaults()

    def sync_hotkey_safety() -> None:
        hotkeys.full_capture_enabled = not (
            config.kb_mode and config.disable_ctrl_tap_in_kb
        )

    window.config_changed.connect(sync_hotkey_safety)

    def on_hotkey(hk_id: int) -> None:
        if hk_id == HOTKEY_CLIPBOARD_SOLVE:
            window.trigger_clipboard_solve()
        elif hk_id == HOTKEY_CAPTURE_FULL:
            window.trigger_full_capture()
        elif hk_id == HOTKEY_CAPTURE_REGION:
            window.trigger_region_capture()
        elif hk_id == HOTKEY_TOGGLE_VISIBLE:
            window.toggle_visibility()
        elif hk_id == HOTKEY_COPY_ANSWER:
            window.copy_last_answer()

    hotkeys.hotkey_pressed.connect(on_hotkey)

    # System tray menu (dynamically localized on language switch)
    tray = QSystemTrayIcon(create_tray_icon(), app)

    menu = QMenu()
    act_toggle = QAction(menu)
    act_clip = QAction(menu)
    act_full = QAction(menu)
    act_region = QAction(menu)
    act_settings = QAction(menu)
    act_quit = QAction(menu)

    def refresh_tray_labels() -> None:
        lang = config.ui_lang
        tray.setToolTip(tr(lang, "tray_tip"))
        act_toggle.setText(tr(lang, "tray_toggle"))
        act_clip.setText(tr(lang, "tray_clip"))
        act_region.setText(tr(lang, "tray_region"))
        act_full.setText(tr(lang, "tray_full"))
        act_settings.setText(tr(lang, "tray_settings"))
        act_quit.setText(tr(lang, "tray_quit"))

    refresh_tray_labels()
    window.config_changed.connect(refresh_tray_labels)

    act_toggle.triggered.connect(window.toggle_visibility)
    act_clip.triggered.connect(window.trigger_clipboard_solve)
    act_full.triggered.connect(window.trigger_full_capture)
    act_region.triggered.connect(window.trigger_region_capture)
    act_settings.triggered.connect(window.open_settings)
    act_quit.triggered.connect(app.quit)

    menu.addAction(act_toggle)
    menu.addSeparator()
    menu.addAction(act_clip)
    menu.addAction(act_region)
    menu.addAction(act_full)
    menu.addSeparator()
    menu.addAction(act_settings)
    menu.addAction(act_quit)

    tray.setContextMenu(menu)
    tray.activated.connect(
        lambda reason: window.toggle_visibility()
        if reason == QSystemTrayIcon.ActivationReason.Trigger
        else None
    )
    tray.show()

    window.quit_requested.connect(app.quit)
    app.aboutToQuit.connect(hotkeys.unregister_all)

    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
