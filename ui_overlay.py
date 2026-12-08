"""Main frameless, always-on-top, capture-excluded overlay window."""

from __future__ import annotations

from dataclasses import dataclass, field
import re

import markdown
from PyQt6.QtCore import QPoint, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizeGrip,
    QSlider,
    QTabBar,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from capture import RegionSelector, capture_active_screen
from config import AppConfig, load_effective_system_prompt, save_config
from gemini_client import GeminiWorker
from pii_masker import mask_pii
from stealth import apply_stealth
from ui_settings import SettingsDialog

HTML_TEMPLATE = """<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
  body {{
    color: #e6edf3;
    font-family: "Segoe UI", -apple-system, sans-serif;
    font-size: {font_size}px;
    line-height: 1.4;
    margin: 0;
    padding: 0;
  }}
  h1, h2, h3 {{
    color: #ffffff;
    margin-top: 6px;
    margin-bottom: 4px;
  }}
  h1 {{ font-size: {h1_size}px; }}
  h2 {{ font-size: {h2_size}px; }}
  h3 {{ font-size: {h3_size}px; }}
  p {{ margin: 4px 0; }}
  ul, ol {{ margin: 4px 0; padding-left: 16px; }}
  li {{ margin: 2px 0; }}
  strong {{ color: #ffffff; }}
  code {{
    background-color: #21262d;
    color: #79c0ff;
    padding: 1px 4px;
    border-radius: 3px;
    font-family: "Cascadia Code", "Consolas", monospace;
    font-size: {code_size}px;
  }}
  pre {{
    background-color: #0d1117;
    border: 1px solid #30363d;
    border-radius: 5px;
    padding: 6px 8px;
    margin: 4px 0;
    white-space: pre-wrap;
    word-wrap: break-word;
  }}
  pre code {{
    background-color: transparent;
    color: #e6edf3;
    padding: 0;
    white-space: pre-wrap;
  }}
  .reply-card {{
    background-color: #0d1117;
    border: 1px solid #30363d;
    border-left: 3px solid #58a6ff;
    border-radius: 6px;
    padding: 8px 10px;
    margin: 5px 0 8px 0;
    color: #f0f6fc;
    font-family: "Segoe UI", -apple-system, sans-serif;
    white-space: normal;
  }}
  blockquote {{
    border-left: 2px solid #58a6ff;
    margin: 5px 0;
    padding-left: 8px;
    color: #8b949e;
  }}
  table {{
    border-collapse: collapse;
    margin: 5px 0;
    width: 100%;
  }}
  th, td {{
    border: 1px solid #30363d;
    padding: 3px 6px;
    text-align: left;
  }}
  th {{
    background-color: #1c212c;
  }}
  .muted {{ color: #8b949e; }}
  .accent {{ color: #58a6ff; }}
  .error {{ color: #f85149; }}
  .kbd {{
    background-color: #21262d;
    border: 1px solid #30363d;
    border-radius: 3px;
    padding: 1px 5px;
    font-family: "Cascadia Code", "Consolas", monospace;
    font-size: {code_size}px;
    color: #c9d1d9;
  }}
</style>
</head>
<body>{body}</body>
</html>
"""


class DraggableHeader(QFrame):
    """Top title bar that allows dragging the frameless overlay window."""

    def __init__(self, parent_window: QWidget) -> None:
        super().__init__(parent_window)
        self._window = parent_window
        self._drag_offset: QPoint | None = None
        self.setObjectName("headerBar")
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self._window.frameGeometry().topLeft()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()

    def mouseMoveEvent(self, event) -> None:  # type: ignore[override]
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self._window.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()

    def mouseReleaseEvent(self, event) -> None:  # type: ignore[override]
        self._drag_offset = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        event.accept()


@dataclass
class ChatTabState:
    """Isolated conversation state for one parallel support chat tab."""

    title: str
    history: list[tuple[str, str]] = field(default_factory=list)
    last_answer: str = ""
    last_image: bytes | None = None


class OverlayWindow(QWidget):
    """Main stealth AI assistant overlay."""

    quit_requested = pyqtSignal()
    config_changed = pyqtSignal()

    def __init__(self, config: AppConfig) -> None:
        super().__init__()
        self.config = config
        self._worker: GeminiWorker | None = None
        self._worker_tab: ChatTabState | None = None
        self._pending_turn_label: str = ""
        self._tab_counter: int = 1
        self._tabs: list[ChatTabState] = [ChatTabState(title="Chat 1")]
        self._stealth_active: bool = False
        self._region_selector = RegionSelector(stealth_enabled=self.config.stealth_enabled)
        self._region_selector.region_captured.connect(self._on_region_captured)

        self.setWindowTitle("Screen Assistant")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMinimumSize(260, 200)
        self.resize(self.config.window_width, self.config.window_height)
        self.move(self.config.window_x, self.config.window_y)
        self.setWindowOpacity(max(0.35, min(1.0, self.config.opacity)))

        self._build_ui()
        self._apply_styles()
        self._show_welcome()

    def showEvent(self, event) -> None:  # type: ignore[override]
        super().showEvent(event)
        self._refresh_stealth()

    def closeEvent(self, event) -> None:  # type: ignore[override]
        self._save_geometry()
        super().closeEvent(event)

    def _refresh_stealth(self) -> None:
        self._stealth_active = apply_stealth(self, self.config.stealth_enabled)
        self._region_selector._stealth_enabled = self.config.stealth_enabled
        if self.config.stealth_enabled and self._stealth_active:
            self.stealth_badge.setText("● Hidden from share")
            self.stealth_badge.setStyleSheet("color: #3fb950; font-size: 11px; font-weight: 600;")
        elif not self.config.stealth_enabled:
            self.stealth_badge.setText("● Share-visible")
            self.stealth_badge.setStyleSheet("color: #d29922; font-size: 11px; font-weight: 600;")
        else:
            self.stealth_badge.setText("● Stealth unavailable")
            self.stealth_badge.setStyleSheet("color: #f85149; font-size: 11px; font-weight: 600;")

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        self.container = QFrame(self)
        self.container.setObjectName("mainCard")
        outer.addWidget(self.container)

        layout = QVBoxLayout(self.container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # --- Header bar ---
        header = DraggableHeader(self)
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(12, 8, 8, 8)
        header_layout.setSpacing(6)

        title_col = QVBoxLayout()
        title_col.setSpacing(0)
        title_lbl = QLabel("Screen Assistant")
        title_lbl.setStyleSheet("color: #f0f6fc; font-weight: 700; font-size: 13px;")
        self.stealth_badge = QLabel("● Initializing...")
        self.stealth_badge.setStyleSheet("color: #8b949e; font-size: 11px;")
        title_col.addWidget(title_lbl)
        title_col.addWidget(self.stealth_badge)
        header_layout.addLayout(title_col)
        header_layout.addStretch()

        self.btn_clip = QPushButton("Clip")
        self.btn_clip.setObjectName("accentBtn")
        self.btn_clip.setToolTip("Solve copied customer message with local PII filter (Ctrl+Shift+B)")
        self.btn_clip.clicked.connect(self.trigger_clipboard_solve)

        self.btn_region = QPushButton("Region")
        self.btn_region.setToolTip("Select screen region with mouse (Ctrl+Shift+A)")
        self.btn_region.clicked.connect(self.trigger_region_capture)

        self.btn_copy_1 = QPushButton("Copy 1")
        self.btn_copy_1.setToolTip("Copy Option 1 (Standard EN) as clean text (Ctrl+Shift+C)")
        self.btn_copy_1.clicked.connect(lambda: self.copy_reply_option(0))

        self.btn_copy_2 = QPushButton("Copy 2")
        self.btn_copy_2.setToolTip("Copy Option 2 (De-escalation EN) as clean text")
        self.btn_copy_2.clicked.connect(lambda: self.copy_reply_option(1))

        self.btn_settings = QPushButton("⚙")
        self.btn_settings.setFixedWidth(28)
        self.btn_settings.setToolTip("Settings")
        self.btn_settings.clicked.connect(self.open_settings)

        self.btn_hide = QPushButton("—")
        self.btn_hide.setFixedWidth(28)
        self.btn_hide.setToolTip("Hide to tray (Ctrl+Shift+H)")
        self.btn_hide.clicked.connect(self.hide)

        self.btn_close = QPushButton("×")
        self.btn_close.setObjectName("closeBtn")
        self.btn_close.setFixedWidth(28)
        self.btn_close.setToolTip("Quit Screen Assistant")
        self.btn_close.clicked.connect(self._on_quit_clicked)

        for btn in (
            self.btn_clip,
            self.btn_region,
            self.btn_copy_1,
            self.btn_copy_2,
            self.btn_settings,
            self.btn_hide,
            self.btn_close,
        ):
            header_layout.addWidget(btn)

        layout.addWidget(header)

        # --- Multi-chat tab bar ---
        tab_strip = QFrame()
        tab_strip.setObjectName("tabStrip")
        tab_layout = QHBoxLayout(tab_strip)
        tab_layout.setContentsMargins(8, 4, 8, 4)
        tab_layout.setSpacing(4)

        self.tab_bar = QTabBar()
        self.tab_bar.setObjectName("chatTabs")
        self.tab_bar.setTabsClosable(True)
        self.tab_bar.setExpanding(False)
        self.tab_bar.setDrawBase(False)
        self.tab_bar.addTab("Chat 1")
        self.tab_bar.currentChanged.connect(self._on_tab_changed)
        self.tab_bar.tabCloseRequested.connect(self._on_tab_close_requested)

        self.btn_new_tab = QPushButton("+")
        self.btn_new_tab.setFixedSize(24, 22)
        self.btn_new_tab.setToolTip("Open a new parallel chat tab")
        self.btn_new_tab.clicked.connect(self.add_new_tab)

        self.btn_clear_tab = QPushButton("Clear")
        self.btn_clear_tab.setFixedHeight(22)
        self.btn_clear_tab.setToolTip("Reset history of the current chat tab")
        self.btn_clear_tab.clicked.connect(self.clear_current_tab)

        tab_layout.addWidget(self.tab_bar, stretch=1)
        tab_layout.addWidget(self.btn_new_tab)
        tab_layout.addWidget(self.btn_clear_tab)
        layout.addWidget(tab_strip)

        # --- Status strip ---
        self.status_label = QLabel("Ready")
        self.status_label.setObjectName("statusStrip")
        layout.addWidget(self.status_label)

        # --- Answer view ---
        self.output_view = QTextBrowser()
        self.output_view.setOpenExternalLinks(True)
        self.output_view.setLineWrapMode(QTextBrowser.LineWrapMode.WidgetWidth)
        self.output_view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.output_view.setObjectName("outputView")
        layout.addWidget(self.output_view, stretch=1)

        # --- Footer (follow-up input + opacity + resize grip) ---
        footer = QFrame()
        footer.setObjectName("footerBar")
        footer_layout = QVBoxLayout(footer)
        footer_layout.setContentsMargins(10, 8, 10, 6)
        footer_layout.setSpacing(6)

        input_row = QHBoxLayout()
        input_row.setSpacing(6)
        self.followup_input = QLineEdit()
        self.followup_input.setPlaceholderText("Ask a follow-up or type an English question...")
        self.followup_input.returnPressed.connect(self._on_followup_submit)
        self.btn_send = QPushButton("Ask")
        self.btn_send.setObjectName("accentBtn")
        self.btn_send.clicked.connect(self._on_followup_submit)
        input_row.addWidget(self.followup_input)
        input_row.addWidget(self.btn_send)
        footer_layout.addLayout(input_row)

        bottom_row = QHBoxLayout()
        bottom_row.setContentsMargins(0, 0, 0, 0)
        op_lbl = QLabel("Opacity")
        op_lbl.setStyleSheet("color: #8b949e; font-size: 11px;")
        self.opacity_slider = QSlider(Qt.Orientation.Horizontal)
        self.opacity_slider.setRange(40, 100)
        self.opacity_slider.setValue(int(self.config.opacity * 100))
        self.opacity_slider.setFixedWidth(90)
        self.opacity_slider.valueChanged.connect(self._on_opacity_changed)

        self.model_lbl = QLabel(self.config.model)
        self.model_lbl.setStyleSheet("color: #6e7681; font-size: 11px;")

        grip = QSizeGrip(self)
        grip.setFixedSize(14, 14)

        bottom_row.addWidget(op_lbl)
        bottom_row.addWidget(self.opacity_slider)
        bottom_row.addStretch()
        bottom_row.addWidget(self.model_lbl)
        bottom_row.addWidget(grip)
        footer_layout.addLayout(bottom_row)

        layout.addWidget(footer)

    def _format_html(self, body: str) -> str:
        fs = max(8, min(18, int(self.config.font_size)))
        return HTML_TEMPLATE.format(
            body=body,
            font_size=fs,
            h1_size=fs + 2,
            h2_size=fs + 1,
            h3_size=fs + 1,
            code_size=max(8, fs - 1),
        )

    def _show_welcome(self) -> None:
        key_notice = ""
        if not self.config.api_key:
            key_notice = (
                "<p class='error'><b>API key not set yet.</b> "
                "Click <b>⚙</b> in the top bar to enter your Google Gemini API key.</p>"
            )
        _, kb_loaded = load_effective_system_prompt(self.config)
        mode_line = (
            "<p class='accent'><b>● Custom Support KB Active</b> (synced live from flows/ • local PII filter ON)</p>"
            if kb_loaded
            else "<p class='muted'>Standard mode (enable Custom Support KB Mode in ⚙ to load flows/ KB)</p>"
        )
        body = f"""
        <h3>AI Support Copilot HUD</h3>
        {key_notice}
        {mode_line}
        <p>Multi-chat workflow (each tab keeps its own dialogue history):</p>
        <ul>
          <li><b>Same customer:</b> press <span class="kbd">Ctrl+Shift+A</span> (select message only) or <span class="kbd">Ctrl+Shift+B</span> (clipboard) or type admin facts in <b>Ask</b> — continues this tab!</li>
          <li><b>New customer:</b> click <b>+</b> to open a fresh tab (or <b>Clear</b> on a finished chat).</li>
          <li><b>Copy clean EN:</b> click <b>Copy 1</b> (<span class="kbd">Ctrl+Shift+C</span>) or <b>Copy 2</b>.</li>
          <li><span class="kbd">Ctrl+Shift+H</span> — Hide / Show</li>
        </ul>
        """
        self.output_view.setHtml(self._format_html(body))

    def _render_markdown(self, md_text: str) -> None:
        # Render ```text ... ``` reply blocks as clean soft-wrapping HTML cards (Qt <pre> overflows)
        def _replace_text_fence(m: re.Match[str]) -> str:
            inner = m.group(1).strip()
            safe = (
                inner.replace("&", "&amp;")
                .replace("<", "&lt;")
                .replace(">", "&gt;")
                .replace("\n", "<br>")
            )
            return f'<div class="reply-card">{safe}</div>'

        transformed = re.sub(
            r"```(?:text|txt)?\s*\n(.*?)\n```",
            _replace_text_fence,
            md_text,
            flags=re.DOTALL,
        )
        html_body = markdown.markdown(
            transformed,
            extensions=["fenced_code", "tables", "nl2br"],
        )
        self.output_view.setHtml(self._format_html(html_body))

    # --- Multi-tab management ---

    def _current_tab(self) -> ChatTabState:
        idx = self.tab_bar.currentIndex()
        if 0 <= idx < len(self._tabs):
            return self._tabs[idx]
        return self._tabs[0]

    def add_new_tab(self) -> None:
        self._tab_counter += 1
        state = ChatTabState(title=f"Chat {self._tab_counter}")
        self._tabs.append(state)
        new_idx = self.tab_bar.addTab(state.title)
        self.tab_bar.setCurrentIndex(new_idx)
        self._render_active_tab()
        self._set_status(f"{state.title} ready (fresh context)")

    def clear_current_tab(self) -> None:
        tab = self._current_tab()
        tab.history.clear()
        tab.last_answer = ""
        tab.last_image = None
        self._render_active_tab()
        self._set_status(f"{tab.title} cleared")

    def _on_tab_changed(self, _index: int) -> None:
        self._render_active_tab()

    def _on_tab_close_requested(self, index: int) -> None:
        if len(self._tabs) <= 1:
            self.clear_current_tab()
            return
        if 0 <= index < len(self._tabs):
            self._tabs.pop(index)
            self.tab_bar.removeTab(index)
            self._render_active_tab()

    def _render_active_tab(self) -> None:
        tab = self._current_tab()
        turns = len(tab.history)
        if tab.last_answer:
            self._render_markdown(tab.last_answer)
            self._set_status(f"{tab.title} ({turns} turns)  •  Copy 1 / Copy 2")
        else:
            self._show_welcome()
            self._set_status(f"{tab.title} ready")

    # --- Public actions (connected to hotkeys, tray, and buttons) ---

    def toggle_visibility(self) -> None:
        if self.isVisible():
            self.hide()
        else:
            self.show()
            self.raise_()
            self.activateWindow()

    def trigger_full_capture(self) -> None:
        self._set_status("Capturing full screen...")
        # If stealth is disabled, briefly hide so the overlay isn't in the screenshot
        need_temp_hide = self.isVisible() and not self._stealth_active
        if need_temp_hide:
            self.hide()
            QTimer.singleShot(60, lambda: self._capture_full_now(restore=True))
        else:
            self._capture_full_now(restore=False)

    def _capture_full_now(self, restore: bool) -> None:
        try:
            png_bytes = capture_active_screen()
        except Exception as exc:
            if restore:
                self.show()
            self._show_error(f"Screen capture failed: {exc}")
            return

        if restore or not self.isVisible():
            self.show()
            self.raise_()
        self._send_to_gemini(
            image_bytes=png_bytes,
            user_prompt="",
            turn_label="[Full screen capture]",
        )

    def trigger_region_capture(self) -> None:
        self._set_status("Select region on screen (Esc to cancel)...")
        self._region_selector.start_selection()

    def _on_region_captured(self, png_bytes: bytes) -> None:
        if not self.isVisible():
            self.show()
        self.raise_()
        self._send_to_gemini(
            image_bytes=png_bytes,
            user_prompt="",
            turn_label="[Customer message screenshot]",
        )

    def trigger_clipboard_solve(self) -> None:
        clipboard = QGuiApplication.clipboard()
        raw_text = clipboard.text().strip() if clipboard is not None else ""
        if not raw_text:
            self._show_error("Clipboard is empty. Copy a customer message (Ctrl+C) first, then press Ctrl+Shift+B.")
            return

        if not self.isVisible():
            self.show()
        self.raise_()

        redactions = 0
        safe_text = raw_text
        if self.config.mask_pii_enabled:
            safe_text, redactions = mask_pii(raw_text)

        prompt = (
            "Customer message (PII masked locally):\n"
            f"{safe_text}\n\n"
            "Provide the L1 Support action checklist (UA) and 2 ready-to-send Support English replies."
        )
        prefix = f"Clipboard ({redactions} PII masked) • " if redactions else "Clipboard • "
        self._send_to_gemini(
            image_bytes=None,
            user_prompt=prompt,
            status_prefix=prefix,
            turn_label=f"Customer: {safe_text}",
        )

    @staticmethod
    def _strip_markdown(text: str) -> str:
        clean = re.sub(r"```[a-zA-Z]*\s*\n?", "", text)
        clean = clean.replace("```", "")
        clean = re.sub(r"(?m)^#{1,6}\s+", "", clean)
        clean = re.sub(r"\*\*(.+?)\*\*", r"\1", clean)
        clean = re.sub(r"`([^`]+)`", r"\1", clean)
        return clean.strip()

    def _extract_reply_blocks(self, text: str) -> list[str]:
        blocks = re.findall(r"```(?:text|txt)?\s*\n(.*?)\n```", text, re.DOTALL)
        return [b.strip() for b in blocks if b.strip()]

    def copy_reply_option(self, index: int) -> None:
        tab = self._current_tab()
        if not tab.last_answer:
            self._set_status("Nothing to copy yet.")
            return
        blocks = self._extract_reply_blocks(tab.last_answer)
        if index < len(blocks):
            to_copy = blocks[index]
            label = f"Copied Option {index + 1} (clean EN)!"
        elif blocks:
            to_copy = blocks[0]
            label = "Copied Option 1 (clean EN)!"
        else:
            to_copy = self._strip_markdown(tab.last_answer)
            label = "Copied clean text!"
        clipboard = QGuiApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(to_copy)
            self._set_status(label)
            QTimer.singleShot(2000, lambda: self._set_status(f"{tab.title} ready"))

    def copy_last_answer(self) -> None:
        # Default Ctrl+Shift+C copies clean Option 1 EN reply (or clean stripped text)
        self.copy_reply_option(0)

    def open_settings(self) -> None:
        dlg = SettingsDialog(self.config, parent=self)
        if dlg.exec():
            save_config(self.config)
            self._refresh_stealth()
            self.model_lbl.setText(self.config.model)
            self.config_changed.emit()
            self._set_status("Settings saved.")
            self._render_active_tab()

    # --- Gemini interaction ---

    def _on_followup_submit(self) -> None:
        text = self.followup_input.text().strip()
        if not text:
            return
        self.followup_input.clear()
        safe_text = text
        if self.config.mask_pii_enabled:
            safe_text, _ = mask_pii(text)
        tab = self._current_tab()
        # Only re-send last screenshot if this tab has no text history yet (e.g. 1st follow-up after screenshot)
        img = tab.last_image if len(tab.history) <= 1 else None
        self._send_to_gemini(
            image_bytes=img,
            user_prompt=safe_text,
            turn_label=f"Agent / Follow-up: {safe_text}",
        )

    def _send_to_gemini(
        self,
        image_bytes: bytes | None,
        user_prompt: str,
        status_prefix: str = "",
        turn_label: str = "",
    ) -> None:
        if self._worker is not None and self._worker.isRunning():
            self._worker.requestInterruption()
            self._worker.quit()
            self._worker.wait(500)

        tab = self._current_tab()
        self._worker_tab = tab
        self._pending_turn_label = turn_label or user_prompt.strip()
        if image_bytes is not None:
            tab.last_image = image_bytes

        effective_prompt, kb_loaded = load_effective_system_prompt(self.config)
        kb_tag = " [Custom KB]" if kb_loaded else ""
        self._set_status(f"{tab.title} • {status_prefix}Thinking with {self.config.model}{kb_tag}...")
        self.output_view.setHtml(
            self._format_html("<p class='accent'>Analyzing question and generating answer...</p>")
        )

        self._worker = GeminiWorker(
            api_key=self.config.api_key,
            model=self.config.model,
            system_prompt=effective_prompt,
            image_bytes=image_bytes,
            user_prompt=user_prompt,
            previous_answer=tab.last_answer,
            chat_history=tab.history,
            parent=self,
        )
        self._worker.chunk_received.connect(self._on_chunk)
        self._worker.finished_response.connect(self._on_finished)
        self._worker.error_occurred.connect(self._show_error)
        self._worker.start()

    def _on_chunk(self, partial_text: str) -> None:
        tab = self._worker_tab or self._current_tab()
        tab.last_answer = partial_text
        if tab is self._current_tab():
            self._render_markdown(partial_text)

    def _on_finished(self, final_text: str) -> None:
        tab = self._worker_tab or self._current_tab()
        tab.last_answer = final_text
        tab.history.append((self._pending_turn_label, final_text))
        if len(tab.history) > 10:
            tab.history = tab.history[-10:]
        if tab is self._current_tab():
            self._render_markdown(final_text)
            self._set_status(f"{tab.title} ({len(tab.history)} turns)  •  Copy 1 / Copy 2")

    def _show_error(self, message: str) -> None:
        self._set_status("Error")
        safe_msg = message.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        self.output_view.setHtml(
            self._format_html(f"<p class='error'><b>Error:</b> {safe_msg}</p>")
        )

    def _set_status(self, text: str) -> None:
        self.status_label.setText(text)

    def _on_opacity_changed(self, value: int) -> None:
        self.config.opacity = value / 100.0
        self.setWindowOpacity(self.config.opacity)

    def _save_geometry(self) -> None:
        geo = self.geometry()
        self.config.window_x = geo.x()
        self.config.window_y = geo.y()
        self.config.window_width = geo.width()
        self.config.window_height = geo.height()
        save_config(self.config)

    def _on_quit_clicked(self) -> None:
        self._save_geometry()
        self.quit_requested.emit()

    def _apply_styles(self) -> None:
        self.setStyleSheet(
            """
            QFrame#mainCard {
                background-color: rgba(16, 19, 26, 242);
                border: 1px solid rgba(255, 255, 255, 0.14);
                border-radius: 12px;
            }
            QFrame#headerBar {
                background-color: rgba(24, 29, 39, 245);
                border-top-left-radius: 11px;
                border-top-right-radius: 11px;
                border-bottom: 1px solid rgba(255, 255, 255, 0.08);
            }
            QFrame#tabStrip {
                background-color: rgba(18, 22, 30, 240);
                border-bottom: 1px solid rgba(255, 255, 255, 0.07);
            }
            QTabBar#chatTabs::tab {
                background-color: #161b22;
                color: #8b949e;
                border: 1px solid #30363d;
                border-radius: 5px;
                padding: 2px 8px;
                margin-right: 4px;
                font-size: 11px;
                font-weight: 600;
            }
            QTabBar#chatTabs::tab:selected {
                background-color: #1f6feb;
                border-color: #388bfd;
                color: #ffffff;
            }
            QLabel#statusStrip {
                background-color: rgba(22, 27, 34, 180);
                color: #8b949e;
                font-size: 11px;
                padding: 4px 12px;
                border-bottom: 1px solid rgba(255, 255, 255, 0.06);
            }
            QTextBrowser#outputView {
                background-color: transparent;
                border: none;
                padding: 8px 12px;
            }
            QFrame#footerBar {
                background-color: rgba(20, 24, 32, 235);
                border-bottom-left-radius: 11px;
                border-bottom-right-radius: 11px;
                border-top: 1px solid rgba(255, 255, 255, 0.08);
            }
            QPushButton {
                background-color: #21262d;
                color: #e6edf3;
                border: 1px solid #30363d;
                border-radius: 6px;
                padding: 4px 8px;
                font-size: 11.5px;
                font-weight: 500;
            }
            QPushButton:hover {
                background-color: #30363d;
                border-color: #484f58;
            }
            QPushButton#accentBtn {
                background-color: #1f6feb;
                border-color: #388bfd;
                color: #ffffff;
                padding: 5px 12px;
                font-weight: 600;
            }
            QPushButton#accentBtn:hover {
                background-color: #388bfd;
            }
            QPushButton#closeBtn:hover {
                background-color: #da3633;
                border-color: #f85149;
                color: #ffffff;
            }
            QLineEdit {
                background-color: #0d1117;
                color: #e6edf3;
                border: 1px solid #30363d;
                border-radius: 6px;
                padding: 5px 9px;
                font-size: 12.5px;
            }
            QLineEdit:focus {
                border-color: #58a6ff;
            }
            QSlider::groove:horizontal {
                height: 4px;
                background: #30363d;
                border-radius: 2px;
            }
            QSlider::handle:horizontal {
                background: #58a6ff;
                width: 12px;
                margin: -4px 0;
                border-radius: 6px;
            }
            """
        )
