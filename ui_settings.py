"""Settings dialog for AI Screen Copilot (also protected from screen capture)."""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
)

from config import (
    AVAILABLE_MODELS,
    DEFAULT_COCKPIT_URL,
    DEFAULT_KB_PROMPT_PATH,
    DEFAULT_SYSTEM_PROMPT,
    AppConfig,
    fetch_live_cockpit_prompt,
)
from stealth import apply_stealth


class SettingsDialog(QDialog):
    def __init__(self, config: AppConfig, parent=None) -> None:
        super().__init__(parent)
        self._config = config
        self.setWindowTitle("AI Screen Copilot — Settings")
        self.setMinimumWidth(500)
        self.setWindowFlags(
            self.windowFlags()
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self._build_ui()
        self._apply_styles()

    def showEvent(self, event) -> None:  # type: ignore[override]
        super().showEvent(event)
        apply_stealth(self, self._config.stealth_enabled)

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.setContentsMargins(18, 18, 18, 18)

        form = QFormLayout()
        form.setSpacing(9)

        # API key field + show/hide toggle
        key_row = QHBoxLayout()
        self.api_key_input = QLineEdit(self._config.api_key)
        self.api_key_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_key_input.setPlaceholderText("AIzaSy...")
        self.toggle_key_btn = QPushButton("Show")
        self.toggle_key_btn.setFixedWidth(56)
        self.toggle_key_btn.clicked.connect(self._toggle_key_visibility)
        key_row.addWidget(self.api_key_input)
        key_row.addWidget(self.toggle_key_btn)
        form.addRow("Gemini API Key:", key_row)

        hint = QLabel(
            '<a href="https://aistudio.google.com/apikey" style="color:#38bdf8;">'
            "Get a free API key in Google AI Studio ↗</a>"
        )
        hint.setOpenExternalLinks(True)
        form.addRow("", hint)

        # Model selector (editable for any new Gemini ID)
        self.model_combo = QComboBox()
        self.model_combo.setEditable(True)
        self.model_combo.addItems(AVAILABLE_MODELS)
        self.model_combo.setCurrentText(self._config.model)
        form.addRow("Gemini Model:", self.model_combo)

        # Reply language selector
        self.reply_lang_combo = QComboBox()
        self.reply_lang_combo.addItem("Auto (match customer language)", "auto")
        self.reply_lang_combo.addItem("English (EN)", "en")
        self.reply_lang_combo.addItem("Ukrainian (UA)", "uk")
        idx = self.reply_lang_combo.findData(self._config.reply_lang)
        self.reply_lang_combo.setCurrentIndex(idx if idx >= 0 else 0)
        form.addRow("Reply Language:", self.reply_lang_combo)

        # Font size
        self.font_size_spin = QSpinBox()
        self.font_size_spin.setRange(9, 18)
        self.font_size_spin.setSuffix(" px")
        self.font_size_spin.setValue(int(self._config.font_size))
        form.addRow("Answer Font Size:", self.font_size_spin)

        # Stealth mode checkbox
        self.stealth_checkbox = QCheckBox(
            "Hide HUD from screen sharing / recording (WDA_EXCLUDEFROMCAPTURE)"
        )
        self.stealth_checkbox.setChecked(self._config.stealth_enabled)
        form.addRow("Privacy:", self.stealth_checkbox)

        # Support KB + Live Cockpit Tandem
        self.kb_checkbox = QCheckBox(
            "Support Knowledge Base Mode (ground every answer on your SOPs)"
        )
        self.kb_checkbox.setChecked(self._config.kb_mode)
        form.addRow("Support KB:", self.kb_checkbox)

        self.live_sync_checkbox = QCheckBox(
            "Live Tandem Sync with Cockpit Studio (auto-pull /api/prompt & push Jira)"
        )
        self.live_sync_checkbox.setChecked(self._config.live_cockpit_sync)
        form.addRow("Cockpit Tandem:", self.live_sync_checkbox)

        cockpit_row = QHBoxLayout()
        self.cockpit_url_input = QLineEdit(self._config.cockpit_url or DEFAULT_COCKPIT_URL)
        self.cockpit_url_input.setPlaceholderText("http://127.0.0.1:8765")
        self.test_cockpit_btn = QPushButton("Test")
        self.test_cockpit_btn.setFixedWidth(56)
        self.test_cockpit_btn.clicked.connect(self._test_cockpit_connection)
        cockpit_row.addWidget(self.cockpit_url_input)
        cockpit_row.addWidget(self.test_cockpit_btn)
        form.addRow("Cockpit URL:", cockpit_row)

        self.cockpit_status_lbl = QLabel("")
        self.cockpit_status_lbl.setStyleSheet("font-size: 11px; color: #94a3b8;")
        form.addRow("", self.cockpit_status_lbl)

        self.bf_path_input = QLineEdit(self._config.kb_prompt_path or DEFAULT_KB_PROMPT_PATH)
        self.bf_path_input.setPlaceholderText("Fallback path to support_system_prompt.txt")
        form.addRow("Fallback KB File:", self.bf_path_input)

        self.pii_checkbox = QCheckBox(
            "Mask PII locally (emails, cards, wallets, TxIDs, phones, IPs) before API"
        )
        self.pii_checkbox.setChecked(self._config.mask_pii_enabled)
        form.addRow("PII Filter:", self.pii_checkbox)

        self.no_ctrl_checkbox = QCheckBox(
            "Disable single-Ctrl full-screen capture in Support KB mode (recommended)"
        )
        self.no_ctrl_checkbox.setChecked(self._config.disable_ctrl_tap_in_kb)
        form.addRow("Safety:", self.no_ctrl_checkbox)

        layout.addLayout(form)

        # Fallback System prompt
        prompt_header = QHBoxLayout()
        prompt_header.addWidget(QLabel("Fallback System Prompt (used if Support KB Mode is OFF):"))
        prompt_header.addStretch()
        reset_prompt_btn = QPushButton("Reset default")
        reset_prompt_btn.clicked.connect(
            lambda: self.prompt_edit.setPlainText(DEFAULT_SYSTEM_PROMPT)
        )
        prompt_header.addWidget(reset_prompt_btn)
        layout.addLayout(prompt_header)

        self.prompt_edit = QPlainTextEdit(self._config.system_prompt)
        self.prompt_edit.setMinimumHeight(105)
        layout.addWidget(self.prompt_edit)

        hotkeys_info = QLabel(
            "Global Hotkeys:  "
            "<b>Ctrl+Shift+B</b> Clipboard (PII-safe)  •  "
            "<b>Ctrl+Shift+A</b> Select Region  •  "
            "<b>Ctrl+Shift+H</b> Hide/Show  •  "
            "<b>Ctrl+Shift+C</b> Copy Option 1"
        )
        hotkeys_info.setWordWrap(True)
        hotkeys_info.setStyleSheet("color: #94a3b8; font-size: 11px; padding-top: 2px;")
        layout.addWidget(hotkeys_info)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        save_btn = QPushButton("Save Settings")
        save_btn.setObjectName("primaryBtn")
        save_btn.clicked.connect(self._on_save)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(save_btn)
        layout.addLayout(btn_row)

    def _test_cockpit_connection(self) -> None:
        url = self.cockpit_url_input.text().strip()
        txt = fetch_live_cockpit_prompt(url, timeout=1.5)
        if txt:
            self.cockpit_status_lbl.setText(f"✓ Connected! Live KB loaded ({len(txt):,} chars)")
            self.cockpit_status_lbl.setStyleSheet("font-size: 11px; color: #34d399; font-weight: 600;")
        else:
            self.cockpit_status_lbl.setText("✗ Cockpit Studio not reachable (start start.bat or use Fallback KB File)")
            self.cockpit_status_lbl.setStyleSheet("font-size: 11px; color: #fbbf24;")

    def _toggle_key_visibility(self) -> None:
        if self.api_key_input.echoMode() == QLineEdit.EchoMode.Password:
            self.api_key_input.setEchoMode(QLineEdit.EchoMode.Normal)
            self.toggle_key_btn.setText("Hide")
        else:
            self.api_key_input.setEchoMode(QLineEdit.EchoMode.Password)
            self.toggle_key_btn.setText("Show")

    def _on_save(self) -> None:
        self._config.api_key = self.api_key_input.text().strip()
        self._config.model = self.model_combo.currentText().strip() or "gemini-3.5-flash-lite"
        self._config.reply_lang = str(self.reply_lang_combo.currentData() or "auto")
        self._config.font_size = self.font_size_spin.value()
        self._config.stealth_enabled = self.stealth_checkbox.isChecked()
        self._config.kb_mode = self.kb_checkbox.isChecked()
        self._config.live_cockpit_sync = self.live_sync_checkbox.isChecked()
        self._config.cockpit_url = self.cockpit_url_input.text().strip().rstrip("/") or DEFAULT_COCKPIT_URL
        self._config.mask_pii_enabled = self.pii_checkbox.isChecked()
        self._config.disable_ctrl_tap_in_kb = self.no_ctrl_checkbox.isChecked()
        self._config.kb_prompt_path = self.bf_path_input.text().strip() or DEFAULT_KB_PROMPT_PATH
        prompt = self.prompt_edit.toPlainText().strip()
        self._config.system_prompt = prompt or DEFAULT_SYSTEM_PROMPT
        self.accept()

    def _apply_styles(self) -> None:
        self.setStyleSheet(
            """
            QDialog {
                background-color: #0b1120;
                color: #f1f5f9;
                font-family: "Segoe UI", Inter, sans-serif;
                font-size: 12.5px;
            }
            QLabel { color: #cbd5e1; }
            QLineEdit, QComboBox, QPlainTextEdit, QSpinBox {
                background-color: #111827;
                color: #f1f5f9;
                border: 1px solid rgba(148, 163, 184, 0.25);
                border-radius: 7px;
                padding: 6px 9px;
            }
            QLineEdit:focus, QComboBox:focus, QPlainTextEdit:focus {
                border-color: #38bdf8;
            }
            QCheckBox { color: #e2e8f0; spacing: 8px; }
            QPushButton {
                background-color: #1e293b;
                color: #f1f5f9;
                border: 1px solid rgba(148, 163, 184, 0.25);
                border-radius: 7px;
                padding: 6px 13px;
                font-weight: 600;
            }
            QPushButton:hover {
                border-color: #38bdf8;
                color: #38bdf8;
            }
            QPushButton#primaryBtn {
                background-color: #0284c7;
                border-color: #38bdf8;
                color: #ffffff;
                font-weight: 700;
            }
            QPushButton#primaryBtn:hover {
                background-color: #0ea5e9;
            }
            """
        )
