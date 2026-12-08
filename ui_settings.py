"""Settings dialog for Screen Assistant (also protected from screen capture)."""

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

from config import AVAILABLE_MODELS, DEFAULT_KB_PROMPT_PATH, DEFAULT_SYSTEM_PROMPT, AppConfig
from stealth import apply_stealth


class SettingsDialog(QDialog):
    def __init__(self, config: AppConfig, parent=None) -> None:
        super().__init__(parent)
        self._config = config
        self.setWindowTitle("Screen Assistant — Settings")
        self.setMinimumWidth(460)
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
        form.setSpacing(10)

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
            '<a href="https://aistudio.google.com/apikey" style="color:#58a6ff;">'
            "Get a free API key in Google AI Studio</a>"
        )
        hint.setOpenExternalLinks(True)
        form.addRow("", hint)

        # Model selector
        self.model_combo = QComboBox()
        self.model_combo.setEditable(True)
        self.model_combo.addItems(AVAILABLE_MODELS)
        self.model_combo.setCurrentText(self._config.model)
        form.addRow("Model:", self.model_combo)

        # Font size
        self.font_size_spin = QSpinBox()
        self.font_size_spin.setRange(8, 18)
        self.font_size_spin.setSuffix(" px")
        self.font_size_spin.setValue(int(self._config.font_size))
        form.addRow("Answer font size:", self.font_size_spin)

        # Stealth mode checkbox
        self.stealth_checkbox = QCheckBox(
            "Hide window from screen sharing / recording (WDA_EXCLUDEFROMCAPTURE)"
        )
        self.stealth_checkbox.setChecked(self._config.stealth_enabled)
        form.addRow("Privacy:", self.stealth_checkbox)

        # Custom Support KB Mode options
        self.kb_checkbox = QCheckBox(
            "Custom Support KB Mode (auto-load synced flows/ KB on every request)"
        )
        self.kb_checkbox.setChecked(self._config.kb_mode)
        form.addRow("Support KB:", self.kb_checkbox)

        self.pii_checkbox = QCheckBox(
            "Mask PII locally (emails, wallets, TxIDs, cards, phones, IPs) before API"
        )
        self.pii_checkbox.setChecked(self._config.mask_pii_enabled)
        form.addRow("PII Filter:", self.pii_checkbox)

        self.no_ctrl_checkbox = QCheckBox(
            "Disable single-Ctrl full-screen capture in Support KB mode (recommended)"
        )
        self.no_ctrl_checkbox.setChecked(self._config.disable_ctrl_tap_in_kb)
        form.addRow("Safety:", self.no_ctrl_checkbox)

        self.bf_path_input = QLineEdit(self._config.kb_prompt_path or DEFAULT_KB_PROMPT_PATH)
        self.bf_path_input.setPlaceholderText("Path to support_system_prompt.txt")
        form.addRow("KB Prompt:", self.bf_path_input)

        layout.addLayout(form)

        # System prompt
        prompt_header = QHBoxLayout()
        prompt_header.addWidget(QLabel("System Prompt (English instructions):"))
        prompt_header.addStretch()
        reset_prompt_btn = QPushButton("Reset default")
        reset_prompt_btn.clicked.connect(
            lambda: self.prompt_edit.setPlainText(DEFAULT_SYSTEM_PROMPT)
        )
        prompt_header.addWidget(reset_prompt_btn)
        layout.addLayout(prompt_header)

        self.prompt_edit = QPlainTextEdit(self._config.system_prompt)
        self.prompt_edit.setMinimumHeight(130)
        layout.addWidget(self.prompt_edit)

        # Hotkeys reference
        hotkeys_info = QLabel(
            "Global Hotkeys:  "
            "<b>Ctrl+Shift+B</b> Solve Clipboard (PII-safe)  •  "
            "<b>Ctrl+Shift+A</b> Select Region  •  "
            "<b>Ctrl+Shift+H</b> Hide/Show  •  "
            "<b>Ctrl+Shift+C</b> Copy Answer"
        )
        hotkeys_info.setWordWrap(True)
        hotkeys_info.setStyleSheet("color: #8b949e; font-size: 11px; padding-top: 4px;")
        layout.addWidget(hotkeys_info)

        # Action buttons
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        save_btn = QPushButton("Save")
        save_btn.setObjectName("primaryBtn")
        save_btn.clicked.connect(self._on_save)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(save_btn)
        layout.addLayout(btn_row)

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
        self._config.font_size = self.font_size_spin.value()
        self._config.stealth_enabled = self.stealth_checkbox.isChecked()
        self._config.kb_mode = self.kb_checkbox.isChecked()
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
                background-color: #14171f;
                color: #e6edf3;
                font-family: "Segoe UI", sans-serif;
                font-size: 13px;
            }
            QLabel {
                color: #c9d1d9;
            }
            QLineEdit, QComboBox, QPlainTextEdit, QSpinBox {
                background-color: #1c212c;
                color: #e6edf3;
                border: 1px solid #30363d;
                border-radius: 6px;
                padding: 6px 8px;
            }
            QLineEdit:focus, QComboBox:focus, QPlainTextEdit:focus {
                border-color: #58a6ff;
            }
            QCheckBox {
                color: #e6edf3;
                spacing: 8px;
            }
            QPushButton {
                background-color: #21262d;
                color: #e6edf3;
                border: 1px solid #30363d;
                border-radius: 6px;
                padding: 6px 14px;
            }
            QPushButton:hover {
                background-color: #30363d;
            }
            QPushButton#primaryBtn {
                background-color: #238636;
                border-color: #2ea043;
                color: #ffffff;
                font-weight: 600;
            }
            QPushButton#primaryBtn:hover {
                background-color: #2ea043;
            }
            """
        )
