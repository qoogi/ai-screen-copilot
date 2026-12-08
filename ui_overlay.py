"""Main frameless, always-on-top, capture-excluded HUD overlay window."""

from __future__ import annotations

from dataclasses import dataclass, field
import re
import webbrowser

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
from config import (
    AppConfig,
    load_effective_system_prompt,
    save_config,
    send_escalation_to_cockpit,
)
from gemini_client import GeminiWorker
from i18n import tr
from pii_masker import mask_pii
from stealth import apply_stealth
from ui_settings import SettingsDialog

HTML_TEMPLATE = """<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
  body {{
    color: #e2e8f0;
    font-family: "Segoe UI", Inter, -apple-system, sans-serif;
    font-size: {font_size}px;
    line-height: 1.48;
    margin: 0;
    padding: 0;
  }}
  h1, h2, h3 {{
    color: #f8fafc;
    margin-top: 8px;
    margin-bottom: 4px;
    font-weight: 700;
  }}
  h1 {{ font-size: {h1_size}px; }}
  h2 {{ font-size: {h2_size}px; color: #38bdf8; }}
  h3 {{ font-size: {h3_size}px; color: #38bdf8; }}
  p {{ margin: 4px 0; }}
  ul, ol {{ margin: 4px 0 8px 0; padding-left: 17px; }}
  li {{ margin: 3px 0; }}
  strong {{ color: #ffffff; }}
  code {{
    background-color: #1e293b;
    color: #38bdf8;
    padding: 1px 5px;
    border-radius: 4px;
    font-family: "Cascadia Code", "Consolas", monospace;
    font-size: {code_size}px;
  }}
  pre {{
    background-color: #0b1120;
    border: 1px solid #334155;
    border-radius: 7px;
    padding: 7px 9px;
    margin: 5px 0;
    white-space: pre-wrap;
    word-wrap: break-word;
  }}
  pre code {{
    background-color: transparent;
    color: #e2e8f0;
    padding: 0;
    white-space: pre-wrap;
  }}
  .reply-card {{
    background-color: #0b1120;
    border: 1px solid #1e293b;
    border-left: 3px solid #38bdf8;
    border-radius: 8px;
    padding: 9px 11px;
    margin: 6px 0 9px 0;
    color: #f8fafc;
    font-family: "Segoe UI", Inter, -apple-system, sans-serif;
    white-space: normal;
  }}
  .reply-card-alt {{
    border-left-color: #fbbf24;
  }}
  blockquote {{
    border-left: 2px solid #38bdf8;
    margin: 5px 0;
    padding-left: 9px;
    color: #94a3b8;
  }}
  table {{
    border-collapse: collapse;
    margin: 6px 0;
    width: 100%;
  }}
  th, td {{
    border: 1px solid #334155;
    padding: 4px 7px;
    text-align: left;
  }}
  th {{ background-color: #1e293b; color: #cbd5e1; }}
  .muted {{ color: #94a3b8; }}
  .accent {{ color: #38bdf8; }}
  .ok {{ color: #34d399; }}
  .warn {{ color: #fbbf24; }}
  .error {{ color: #fb7185; }}
  .kbd {{
    background-color: #1e293b;
    border: 1px solid #334155;
    border-radius: 4px;
    padding: 1px 5px;
    font-family: "Cascadia Code", "Consolas", monospace;
    font-size: {code_size}px;
    color: #e2e8f0;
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
    """Main stealth AI support assistant HUD (tandem with Cockpit Studio)."""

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

        self.setWindowTitle("AI Screen Copilot")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMinimumSize(320, 260)
        self.resize(self.config.window_width, self.config.window_height)
        self.move(self.config.window_x, self.config.window_y)
        self.setWindowOpacity(max(0.35, min(1.0, self.config.opacity)))

        self._build_ui()
        self._apply_styles()
        self._apply_translations()
        self._show_welcome()

    def _t(self, key: str, **kwargs) -> str:
        return tr(self.config.ui_lang, key, **kwargs)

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
            self.stealth_badge.setText(self._t("stealth_hidden"))
            self.stealth_badge.setStyleSheet("color: #34d399; font-size: 10.5px; font-weight: 700;")
        elif not self.config.stealth_enabled:
            self.stealth_badge.setText(self._t("stealth_visible"))
            self.stealth_badge.setStyleSheet("color: #fbbf24; font-size: 10.5px; font-weight: 700;")
        else:
            self.stealth_badge.setText(self._t("stealth_unavail"))
            self.stealth_badge.setStyleSheet("color: #fb7185; font-size: 10.5px; font-weight: 700;")

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        self.container = QFrame(self)
        self.container.setObjectName("mainCard")
        outer.addWidget(self.container)

        layout = QVBoxLayout(self.container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # --- Row 1: Draggable brand header ---
        header = DraggableHeader(self)
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(11, 8, 8, 7)
        header_layout.setSpacing(7)

        logo_lbl = QLabel("✦")
        logo_lbl.setObjectName("brandLogo")
        logo_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo_lbl.setFixedSize(26, 26)
        header_layout.addWidget(logo_lbl)

        title_col = QVBoxLayout()
        title_col.setSpacing(0)
        title_lbl = QLabel("AI Screen Copilot")
        title_lbl.setStyleSheet("color: #f8fafc; font-weight: 800; font-size: 12.5px;")
        self.stealth_badge = QLabel("● Initializing...")
        self.stealth_badge.setStyleSheet("color: #94a3b8; font-size: 10.5px;")
        title_col.addWidget(title_lbl)
        title_col.addWidget(self.stealth_badge)
        header_layout.addLayout(title_col)
        header_layout.addStretch()

        self.btn_ui_lang = QPushButton("UA")
        self.btn_ui_lang.setObjectName("pillBtn")
        self.btn_ui_lang.setFixedWidth(34)
        self.btn_ui_lang.clicked.connect(self._toggle_ui_lang)

        self.btn_lang = QPushButton("Reply: Auto")
        self.btn_lang.setObjectName("pillBtn")
        self.btn_lang.clicked.connect(self._cycle_reply_lang)

        self.btn_settings = QPushButton("⚙")
        self.btn_settings.setFixedSize(28, 26)
        self.btn_settings.clicked.connect(self.open_settings)

        self.btn_hide = QPushButton("—")
        self.btn_hide.setFixedSize(28, 26)
        self.btn_hide.clicked.connect(self.hide)

        self.btn_close = QPushButton("×")
        self.btn_close.setObjectName("closeBtn")
        self.btn_close.setFixedSize(28, 26)
        self.btn_close.clicked.connect(self._on_quit_clicked)

        for btn in (self.btn_ui_lang, self.btn_lang, self.btn_settings, self.btn_hide, self.btn_close):
            header_layout.addWidget(btn)
        layout.addWidget(header)

        # --- Row 2: Quick Action Bar ---
        action_bar = QFrame()
        action_bar.setObjectName("actionBar")
        act_layout = QHBoxLayout(action_bar)
        act_layout.setContentsMargins(10, 6, 10, 6)
        act_layout.setSpacing(5)

        self.btn_clip = QPushButton("📋 Clip")
        self.btn_clip.setObjectName("accentBtn")
        self.btn_clip.setToolTip("Solve copied customer message with local PII filter (Ctrl+Shift+B)")
        self.btn_clip.clicked.connect(self.trigger_clipboard_solve)

        self.btn_region = QPushButton("✂ Region")
        self.btn_region.setToolTip("Select screen region with mouse (Ctrl+Shift+A)")
        self.btn_region.clicked.connect(self.trigger_region_capture)

        self.btn_copy_1 = QPushButton("Copy 1")
        self.btn_copy_1.setToolTip("Copy Option 1 (Standard) as clean plain text (Ctrl+Shift+C)")
        self.btn_copy_1.clicked.connect(lambda: self.copy_reply_option(0))

        self.btn_copy_2 = QPushButton("Copy 2")
        self.btn_copy_2.setToolTip("Copy Option 2 (De-escalation) as clean plain text")
        self.btn_copy_2.clicked.connect(lambda: self.copy_reply_option(1))

        self.btn_jira = QPushButton("🎫 Jira")
        self.btn_jira.setObjectName("successBtn")
        self.btn_jira.setToolTip("Send escalation to Cockpit Studio Jira Builder (or copy Jira Wiki markup)")
        self.btn_jira.clicked.connect(self.send_to_jira_builder)

        self.btn_cockpit = QPushButton("🌐")
        self.btn_cockpit.setFixedWidth(30)
        self.btn_cockpit.setToolTip("Open Cockpit Studio in browser")
        self.btn_cockpit.clicked.connect(self._open_cockpit_browser)

        for btn in (
            self.btn_clip,
            self.btn_region,
            self.btn_copy_1,
            self.btn_copy_2,
            self.btn_jira,
            self.btn_cockpit,
        ):
            act_layout.addWidget(btn)
        layout.addWidget(action_bar)

        # --- Row 3: Multi-chat tab bar ---
        tab_strip = QFrame()
        tab_strip.setObjectName("tabStrip")
        tab_layout = QHBoxLayout(tab_strip)
        tab_layout.setContentsMargins(10, 4, 10, 4)
        tab_layout.setSpacing(5)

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
        self.followup_input.setPlaceholderText("Add admin notes or follow-up message in this chat...")
        self.followup_input.returnPressed.connect(self._on_followup_submit)
        self.btn_send = QPushButton("Ask")
        self.btn_send.setObjectName("accentBtn")
        self.btn_send.clicked.connect(self._on_followup_submit)
        input_row.addWidget(self.followup_input)
        input_row.addWidget(self.btn_send)
        footer_layout.addLayout(input_row)

        bottom_row = QHBoxLayout()
        bottom_row.setContentsMargins(0, 0, 0, 0)
        self.op_lbl = QLabel("Opacity")
        self.op_lbl.setStyleSheet("color: #94a3b8; font-size: 11px;")
        self.opacity_slider = QSlider(Qt.Orientation.Horizontal)
        self.opacity_slider.setRange(40, 100)
        self.opacity_slider.setValue(int(self.config.opacity * 100))
        self.opacity_slider.setFixedWidth(86)
        self.opacity_slider.valueChanged.connect(self._on_opacity_changed)

        self.model_lbl = QLabel(self.config.model)
        self.model_lbl.setStyleSheet("color: #64748b; font-size: 11px; font-family: Consolas, monospace;")

        grip = QSizeGrip(self)
        grip.setFixedSize(14, 14)

        bottom_row.addWidget(self.op_lbl)
        bottom_row.addWidget(self.opacity_slider)
        bottom_row.addStretch()
        bottom_row.addWidget(self.model_lbl)
        bottom_row.addWidget(grip)
        footer_layout.addLayout(bottom_row)

        layout.addWidget(footer)

    def _apply_translations(self) -> None:
        self.btn_ui_lang.setText("EN" if self.config.ui_lang == "uk" else "UA")
        self.btn_ui_lang.setToolTip(self._t("tip_ui_lang"))
        self._sync_lang_btn_label()
        self.btn_lang.setToolTip(self._t("tip_reply_lang"))
        self.btn_settings.setToolTip(self._t("tip_settings"))
        self.btn_hide.setToolTip(self._t("tip_hide"))
        self.btn_close.setToolTip(self._t("tip_quit"))
        self.btn_clip.setText(self._t("btn_clip"))
        self.btn_clip.setToolTip(self._t("tip_clip"))
        self.btn_region.setText(self._t("btn_region"))
        self.btn_region.setToolTip(self._t("tip_region"))
        self.btn_copy_1.setText(self._t("btn_copy1"))
        self.btn_copy_1.setToolTip(self._t("tip_copy1"))
        self.btn_copy_2.setText(self._t("btn_copy2"))
        self.btn_copy_2.setToolTip(self._t("tip_copy2"))
        self.btn_jira.setText(self._t("btn_jira"))
        self.btn_jira.setToolTip(self._t("tip_jira"))
        self.btn_cockpit.setToolTip(self._t("tip_cockpit"))
        self.btn_new_tab.setToolTip(self._t("tip_new_tab"))
        self.btn_clear_tab.setText(self._t("btn_clear"))
        self.btn_clear_tab.setToolTip(self._t("tip_clear_tab"))
        self.followup_input.setPlaceholderText(self._t("ph_followup"))
        self.btn_send.setText(self._t("btn_ask"))
        self.op_lbl.setText(self._t("lbl_opacity"))
        prefix = self._t("chat_prefix")
        for i, tab in enumerate(self._tabs):
            m = re.search(r"(\d+)$", tab.title)
            num = m.group(1) if m else str(i + 1)
            tab.title = f"{prefix} {num}"
            self.tab_bar.setTabText(i, tab.title)
        self._refresh_stealth()

    def _toggle_ui_lang(self) -> None:
        self.config.ui_lang = "en" if self.config.ui_lang == "uk" else "uk"
        save_config(self.config)
        self._apply_translations()
        self.config_changed.emit()
        self._render_active_tab()
        self._set_status(self._t("st_ui_lang"))

    def _sync_lang_btn_label(self) -> None:
        key_map = {"auto": "reply_auto", "en": "reply_en", "uk": "reply_uk"}
        self.btn_lang.setText(self._t(key_map.get(self.config.reply_lang, "reply_auto")))

    def _cycle_reply_lang(self) -> None:
        order = ["auto", "en", "uk"]
        cur = self.config.reply_lang if self.config.reply_lang in order else "auto"
        self.config.reply_lang = order[(order.index(cur) + 1) % len(order)]
        save_config(self.config)
        self._sync_lang_btn_label()
        self._set_status(self._t("st_reply_lang", lang=self.config.reply_lang.upper()))

    def _open_cockpit_browser(self) -> None:
        url = (self.config.cockpit_url or "http://127.0.0.1:8765").strip()
        webbrowser.open(url)
        self._set_status(self._t("st_opened", url=url))

    def _format_html(self, body: str) -> str:
        fs = max(9, min(18, int(self.config.font_size)))
        return HTML_TEMPLATE.format(
            body=body,
            font_size=fs,
            h1_size=fs + 2,
            h2_size=fs + 1,
            h3_size=fs + 1,
            code_size=max(9, fs - 1),
        )

    def _show_welcome(self) -> None:
        key_notice = f"<p class='error'>{self._t('welcome_no_key')}</p>" if not self.config.api_key else ""
        _, kb_source = load_effective_system_prompt(self.config)
        if kb_source == "live":
            mode_line = f"<p class='ok'>{self._t('welcome_kb_live')}</p>"
        elif kb_source == "file":
            mode_line = f"<p class='accent'>{self._t('welcome_kb_file')}</p>"
        else:
            mode_line = f"<p class='muted'>{self._t('welcome_kb_off')}</p>"

        body = f"""
        <h3>{self._t('welcome_title')}</h3>
        {key_notice}
        {mode_line}
        <p>{self._t('welcome_intro')}</p>
        <ul>
          <li>{self._t('welcome_li1')}</li>
          <li>{self._t('welcome_li2')}</li>
          <li>{self._t('welcome_li3')}</li>
          <li>{self._t('welcome_li4')}</li>
        </ul>
        """
        self.output_view.setHtml(self._format_html(body))

    def _render_markdown(self, md_text: str) -> None:
        card_idx = 0

        def _replace_text_fence(m: re.Match[str]) -> str:
            nonlocal card_idx
            inner = m.group(1).strip()
            safe = (
                inner.replace("&", "&amp;")
                .replace("<", "&lt;")
                .replace(">", "&gt;")
                .replace("\n", "<br>")
            )
            cls = "reply-card reply-card-alt" if card_idx == 1 else "reply-card"
            card_idx += 1
            return f'<div class="{cls}">{safe}</div>'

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
        state = ChatTabState(title=f"{self._t('chat_prefix')} {self._tab_counter}")
        self._tabs.append(state)
        new_idx = self.tab_bar.addTab(state.title)
        self.tab_bar.setCurrentIndex(new_idx)
        self._render_active_tab()
        self._set_status(self._t("st_fresh", tab=state.title))

    def clear_current_tab(self) -> None:
        tab = self._current_tab()
        tab.history.clear()
        tab.last_answer = ""
        tab.last_image = None
        self._render_active_tab()
        self._set_status(self._t("st_cleared", tab=tab.title))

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
            self._set_status(self._t("st_turns", tab=tab.title, n=turns))
        else:
            self._show_welcome()
            self._set_status(self._t("st_tab_ready", tab=tab.title))

    # --- Tandem Jira Handoff ---

    def send_to_jira_builder(self) -> None:
        tab = self._current_tab()
        if not tab.last_answer and not tab.history:
            self._set_status(self._t("st_jira_empty"))
            return

        combined_user = "\n".join(u for u, _ in tab.history if u)
        ans = tab.last_answer or ""

        # Extract department hint from AI answer
        dept = "Payments & Finance L2"
        esc_match = re.search(r"Escalation:\s*Yes\s*(?:\(([^)]+)\)|[-—:]\s*([^\n]+))", ans, re.I)
        if esc_match:
            dept = (esc_match.group(1) or esc_match.group(2) or dept).strip()
        elif re.search(r"self[-\s]?exclusion|gambling harm|vip", combined_user + " " + ans, re.I):
            dept = "VIP & Responsible Gaming"
        elif re.search(r"\bkyc\b|verification|source of funds|\bsof\b|2fa", combined_user + " " + ans, re.I):
            dept = "KYC & Verification"
        elif re.search(r"chargeback|hack|compromised|risk|duplicate|vpn", combined_user + " " + ans, re.I):
            dept = "Risk, Fraud & Compliance"
        elif re.search(r"slot|live casino|dealer|round", combined_user + " " + ans, re.I):
            dept = "Game Providers & Technical L2"
        elif re.search(r"sportsbook|bet slip|settlement|tennis|cash out", combined_user + " " + ans, re.I):
            dept = "Sportsbook Trading"

        priority = "URGENT" if re.search(r"urgent|self[-\s]?exclusion|hack|compromised", combined_user + " " + ans, re.I) else "Normal"

        # Extract payment method / amount / ref
        m_amt = re.search(r"([€$£]\s*\d+(?:[.,]\d+)?|\b\d+(?:[.,]\d+)?\s*(?:EUR|USD|GBP|USDT|BTC|ETH)\b)", combined_user, re.I)
        m_method = re.search(r"\b(Visa|Mastercard|Apple Pay|Google Pay|Skrill|Neteller|PayPal|MiFinity|SEPA|Bank Transfer|TRC-20|ERC-20|BEP-20)\b", combined_user, re.I)
        m_ref = re.search(r"\b(0x[a-fA-F0-9]{64}|[a-fA-F0-9]{64}|ARN[A-Z0-9-]{4,24}|(?:ref|round|bet|ticket)\s*[:#-]?\s*[A-Z0-9-]{5,24})\b", combined_user, re.I)

        asset = " / ".join(x for x in [m_method.group(1) if m_method else "", m_amt.group(1) if m_amt else ""] if x)
        ref = m_ref.group(1) if m_ref else ""

        bullets = re.findall(r"(?m)^[-*]\s+(.+)$", ans.split("### Option 1")[0])
        checks = "; ".join(self._strip_markdown(b) for b in bullets[:4]) if bullets else "Reviewed player chat and verified SOP rules on L1."
        summary = self._strip_markdown(combined_user[-280:]).replace("\n", " ").strip() or "Escalated from AI Screen Copilot HUD."

        payload = {
            "department": dept,
            "priority": priority,
            "issueType": f"L2 Escalation ({tab.title})",
            "asset": asset,
            "ref": ref,
            "summary": summary,
            "checks": checks,
        }

        if self.config.live_cockpit_sync and send_escalation_to_cockpit(self.config.cockpit_url, payload):
            self._set_status(self._t("st_jira_sent"))
            QTimer.singleShot(2500, lambda: self._set_status(self._t("st_tab_ready", tab=tab.title)))
            return

        # Offline fallback: copy clean Jira Wiki Markup directly to clipboard
        jira_wiki = "\n".join(
            [
                "h3. Escalation Details",
                "||Field||Value||",
                f"|*Department*|{dept}|",
                f"|*Priority*|{priority}|",
                f"|*Method / Amount*|{asset or '-'}|",
                f"|*Ref / ARN / TxID*|{{{{{ref or '-'}}}}}|",
                "",
                "h3. Summary",
                summary,
                "",
                "h3. L1 Checks Completed",
                f"* {checks}",
            ]
        )
        clipboard = QGuiApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(jira_wiki)
        self._set_status(self._t("st_jira_copied"))
        QTimer.singleShot(2500, lambda: self._set_status(self._t("st_tab_ready", tab=tab.title)))

    # --- Public actions ---

    def toggle_visibility(self) -> None:
        if self.isVisible():
            self.hide()
        else:
            self.show()
            self.raise_()
            self.activateWindow()

    def trigger_full_capture(self) -> None:
        self._set_status("Capturing full screen...")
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
            "Provide the L1 Support action checklist and 2 ready-to-send customer replies."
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
            self._set_status(self._t("st_nothing_copy"))
            return
        blocks = self._extract_reply_blocks(tab.last_answer)
        if index < len(blocks):
            to_copy = blocks[index]
            label = self._t("st_copied_opt", n=index + 1)
        elif blocks:
            to_copy = blocks[0]
            label = self._t("st_copied_opt", n=1)
        else:
            to_copy = self._strip_markdown(tab.last_answer)
            label = self._t("st_copied_clean")
        clipboard = QGuiApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(to_copy)
            self._set_status(label)
            QTimer.singleShot(2000, lambda: self._set_status(self._t("st_tab_ready", tab=tab.title)))

    def copy_last_answer(self) -> None:
        self.copy_reply_option(0)

    def open_settings(self) -> None:
        dlg = SettingsDialog(self.config, parent=self)
        if dlg.exec():
            save_config(self.config)
            self._apply_translations()
            self.model_lbl.setText(self.config.model)
            self.config_changed.emit()
            self._set_status(self._t("st_settings_saved"))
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

        effective_prompt, kb_source = load_effective_system_prompt(self.config)
        kb_tag = " [Live Cockpit KB]" if kb_source == "live" else " [Local KB]" if kb_source == "file" else ""
        self._set_status(self._t("st_thinking", tab=tab.title, prefix=status_prefix, model=self.config.model, kb=kb_tag))
        self.output_view.setHtml(
            self._format_html(f"<p class='accent'>{self._t('html_analyzing')}</p>")
        )

        self._worker = GeminiWorker(
            api_key=self.config.api_key,
            model=self.config.model,
            system_prompt=effective_prompt,
            image_bytes=image_bytes,
            user_prompt=user_prompt,
            previous_answer=tab.last_answer,
            chat_history=tab.history,
            ui_lang=self.config.ui_lang,
            reply_lang=self.config.reply_lang,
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
            self._set_status(self._t("st_turns", tab=tab.title, n=len(tab.history)))

    def _show_error(self, message: str) -> None:
        self._set_status(self._t("st_error"))
        safe_msg = message.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        self.output_view.setHtml(
            self._format_html(f"<p class='error'><b>{self._t('err_prefix')}</b> {safe_msg}</p>")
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
                background-color: rgba(11, 17, 32, 246);
                border: 1px solid rgba(56, 189, 248, 0.28);
                border-radius: 13px;
            }
            QFrame#headerBar {
                background-color: rgba(17, 24, 39, 250);
                border-top-left-radius: 12px;
                border-top-right-radius: 12px;
                border-bottom: 1px solid rgba(148, 163, 184, 0.16);
            }
            QLabel#brandLogo {
                background-color: #0284c7;
                color: #ffffff;
                border-radius: 7px;
                font-size: 13px;
                font-weight: 900;
            }
            QFrame#actionBar {
                background-color: rgba(15, 23, 42, 245);
                border-bottom: 1px solid rgba(148, 163, 184, 0.14);
            }
            QFrame#tabStrip {
                background-color: rgba(13, 19, 34, 240);
                border-bottom: 1px solid rgba(148, 163, 184, 0.12);
            }
            QTabBar#chatTabs::tab {
                background-color: #111827;
                color: #94a3b8;
                border: 1px solid rgba(148, 163, 184, 0.2);
                border-radius: 6px;
                padding: 3px 9px;
                margin-right: 4px;
                font-size: 11px;
                font-weight: 600;
            }
            QTabBar#chatTabs::tab:selected {
                background-color: rgba(56, 189, 248, 0.18);
                border-color: #38bdf8;
                color: #38bdf8;
            }
            QLabel#statusStrip {
                background-color: rgba(17, 24, 39, 210);
                color: #94a3b8;
                font-size: 11px;
                padding: 4px 12px;
                border-bottom: 1px solid rgba(148, 163, 184, 0.1);
            }
            QTextBrowser#outputView {
                background-color: transparent;
                border: none;
                padding: 9px 13px;
            }
            QFrame#footerBar {
                background-color: rgba(17, 24, 39, 248);
                border-bottom-left-radius: 12px;
                border-bottom-right-radius: 12px;
                border-top: 1px solid rgba(148, 163, 184, 0.16);
            }
            QPushButton {
                background-color: #1e293b;
                color: #f1f5f9;
                border: 1px solid rgba(148, 163, 184, 0.24);
                border-radius: 7px;
                padding: 4px 9px;
                font-size: 11.5px;
                font-weight: 600;
            }
            QPushButton:hover {
                border-color: #38bdf8;
                color: #38bdf8;
                background-color: #243247;
            }
            QPushButton#pillBtn {
                background-color: rgba(56, 189, 248, 0.12);
                border-color: rgba(56, 189, 248, 0.35);
                color: #38bdf8;
                font-size: 11px;
                padding: 3px 8px;
            }
            QPushButton#accentBtn {
                background-color: #0284c7;
                border-color: #38bdf8;
                color: #ffffff;
                padding: 5px 11px;
                font-weight: 700;
            }
            QPushButton#accentBtn:hover {
                background-color: #0ea5e9;
                color: #ffffff;
            }
            QPushButton#successBtn {
                background-color: rgba(16, 185, 129, 0.16);
                border-color: rgba(52, 211, 153, 0.48);
                color: #34d399;
                font-weight: 700;
            }
            QPushButton#successBtn:hover {
                background-color: #10b981;
                color: #052e16;
            }
            QPushButton#closeBtn:hover {
                background-color: #e11d48;
                border-color: #fb7185;
                color: #ffffff;
            }
            QLineEdit {
                background-color: #080d18;
                color: #f1f5f9;
                border: 1px solid rgba(148, 163, 184, 0.26);
                border-radius: 7px;
                padding: 6px 9px;
                font-size: 12px;
            }
            QLineEdit:focus {
                border-color: #38bdf8;
            }
            QSlider::groove:horizontal {
                height: 4px;
                background: #1e293b;
                border-radius: 2px;
            }
            QSlider::handle:horizontal {
                background: #38bdf8;
                width: 12px;
                margin: -4px 0;
                border-radius: 6px;
            }
            """
        )
