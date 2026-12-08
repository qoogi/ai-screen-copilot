"""Settings dialog for AI Screen Copilot (EN/UA localized & capture-excluded)."""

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
from i18n import tr
from stealth import apply_stealth


class SettingsDialog(QDialog):
    def __init__(self, config: AppConfig, parent=None) -> None:
        super().__init__(parent)
        self._config = config
        self._lang = config.ui_lang if config.ui_lang in ("en", "uk") else "en"
        self.setWindowTitle(self._t("set_title"))
        self.setMinimumWidth(510)
        self.setWindowFlags(
            self.windowFlags()
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self._build_ui()
        self._apply_styles()

    def _t(self, key: str, **kwargs) -> str:
        return tr(self._lang, key, **kwargs)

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
        self.toggle_key_btn = QPushButton(self._t("set_show"))
        self.toggle_key_btn.setFixedWidth(74)
        self.toggle_key_btn.clicked.connect(self._toggle_key_visibility)
        key_row.addWidget(self.api_key_input)
        key_row.addWidget(self.toggle_key_btn)
        form.addRow(self._t("set_api_key"), key_row)

        hint = QLabel(
            f'<a href="https://aistudio.google.com/apikey" style="color:#38bdf8;">'
            f'{self._t("set_get_key")}</a>'
        )
        hint.setOpenExternalLinks(True)
        form.addRow("", hint)

        # Model selector
        self.model_combo = QComboBox()
        self.model_combo.setEditable(True)
        self.model_combo.addItems(AVAILABLE_MODELS)
        self.model_combo.setCurrentText(self._config.model)
        form.addRow(self._t("set_model"), self.model_combo)

        # Interface Language selector
        self.ui_lang_combo = QComboBox()
        self.ui_lang_combo.addItem("English (EN)", "en")
        self.ui_lang_combo.addItem("Українська (UA)", "uk")
        u_idx = self.ui_lang_combo.findData(self._config.ui_lang)
        self.ui_lang_combo.setCurrentIndex(u_idx if u_idx >= 0 else 0)
        form.addRow(self._t("set_ui_lang"), self.ui_lang_combo)

        # Reply language selector
        self.reply_lang_combo = QComboBox()
        self.reply_lang_combo.addItem(self._t("opt_reply_auto"), "auto")
        self.reply_lang_combo.addItem(self._t("opt_reply_en"), "en")
        self.reply_lang_combo.addItem(self._t("opt_reply_uk"), "uk")
        idx = self.reply_lang_combo.findData(self._config.reply_lang)
        self.reply_lang_combo.setCurrentIndex(idx if idx >= 0 else 0)
        form.addRow(self._t("set_reply_lang"), self.reply_lang_combo)

        # Font size
        self.font_size_spin = QSpinBox()
        self.font_size_spin.setRange(9, 18)
        self.font_size_spin.setSuffix(" px")
        self.font_size_spin.setValue(int(self._config.font_size))
        form.addRow(self._t("set_font"), self.font_size_spin)

        # Stealth mode checkbox
        self.stealth_checkbox = QCheckBox(self._t("chk_stealth"))
        self.stealth_checkbox.setChecked(self._config.stealth_enabled)
        form.addRow(self._t("set_privacy"), self.stealth_checkbox)

        # Support KB + Live Cockpit Tandem
        self.kb_checkbox = QCheckBox(self._t("chk_kb"))
        self.kb_checkbox.setChecked(self._config.kb_mode)
        form.addRow(self._t("set_kb"), self.kb_checkbox)

        self.live_sync_checkbox = QCheckBox(self._t("chk_live_sync"))
        self.live_sync_checkbox.setChecked(self._config.live_cockpit_sync)
        form.addRow(self._t("set_tandem"), self.live_sync_checkbox)

        cockpit_row = QHBoxLayout()
        self.cockpit_url_input = QLineEdit(self._config.cockpit_url or DEFAULT_COCKPIT_URL)
        self.cockpit_url_input.setPlaceholderText("http://127.0.0.1:8765")
        self.test_cockpit_btn = QPushButton(self._t("btn_test"))
        self.test_cockpit_btn.setFixedWidth(64)
        self.test_cockpit_btn.clicked.connect(self._test_cockpit_connection)
        cockpit_row.addWidget(self.cockpit_url_input)
        cockpit_row.addWidget(self.test_cockpit_btn)
        form.addRow(self._t("set_cockpit_url"), cockpit_row)

        self.cockpit_status_lbl = QLabel("")
        self.cockpit_status_lbl.setStyleSheet("font-size: 11px; color: #94a3b8;")
        form.addRow("", self.cockpit_status_lbl)

        self.bf_path_input = QLineEdit(self._config.kb_prompt_path or DEFAULT_KB_PROMPT_PATH)
        self.bf_path_input.setPlaceholderText(self._t("ph_fallback_kb"))
        form.addRow(self._t("set_fallback_kb"), self.bf_path_input)

        self.pii_checkbox = QCheckBox(self._t("chk_pii"))
        self.pii_checkbox.setChecked(self._config.mask_pii_enabled)
        form.addRow(self._t("set_pii"), self.pii_checkbox)

        self.no_ctrl_checkbox = QCheckBox(self._t("chk_no_ctrl"))
        self.no_ctrl_checkbox.setChecked(self._config.disable_ctrl_tap_in_kb)
        form.addRow(self._t("set_safety"), self.no_ctrl_checkbox)

        layout.addLayout(form)

        # Fallback System prompt
        prompt_header = QHBoxLayout()
        prompt_header.addWidget(QLabel(self._t("set_sys_prompt")))
        prompt_header.addStretch()
        reset_prompt_btn = QPushButton(self._t("btn_reset_default"))
        reset_prompt_btn.clicked.connect(
            lambda: self.prompt_edit.setPlainText(DEFAULT_SYSTEM_PROMPT)
        )
        prompt_header.addWidget(reset_prompt_btn)
        layout.addLayout(prompt_header)

        self.prompt_edit = QPlainTextEdit(self._config.system_prompt)
        self.prompt_edit.setMinimumHeight(95)
        layout.addWidget(self.prompt_edit)

        hotkeys_info = QLabel(self._t("set_hotkeys"))
        hotkeys_info.setWordWrap(True)
        hotkeys_info.setStyleSheet("color: #94a3b8; font-size: 11px; padding-top: 2px;")
        layout.addWidget(hotkeys_info)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        cancel_btn = QPushButton(self._t("btn_cancel"))
        cancel_btn.clicked.connect(self.reject)
        save_btn = QPushButton(self._t("btn_save"))
        save_btn.setObjectName("primaryBtn")
        save_btn.clicked.connect(self._on_save)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(save_btn)
        layout.addLayout(btn_row)

    def _test_cockpit_connection(self) -> None:
        url = self.cockpit_url_input.text().strip()
        txt = fetch_live_cockpit_prompt(url, timeout=1.5)
        if txt:
            self.cockpit_status_lbl.setText(self._t("test_ok", n=len(txt)))
            self.cockpit_status_lbl.setStyleSheet("font-size: 11px; color: #34d399; font-weight: 600;")
        else:
            self.cockpit_status_lbl.setText(self._t("test_fail"))
            self.cockpit_status_lbl.setStyleSheet("font-size: 11px; color: #fbbf24;")

    def _toggle_key_visibility(self) -> None:
        if self.api_key_input.echoMode() == QLineEdit.EchoMode.Password:
            self.api_key_input.setEchoMode(QLineEdit.EchoMode.Normal)
            self.toggle_key_btn.setText(self._t("set_hide"))
        else:
            self.api_key_input.setEchoMode(QLineEdit.EchoMode.Password)
            self.toggle_key_btn.setText(self._t("set_show"))

    def _on_save(self) -> None:
        self._config.api_key = self.api_key_input.text().strip()
        self._config.model = self.model_combo.currentText().strip() or "gemini-3.5-flash-lite"
        self._config.ui_lang = str(self.ui_lang_combo.currentData() or "en")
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
