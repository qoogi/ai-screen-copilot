# AI Screen Copilot (Gemini 3 / 4 Vision + Live Cockpit Tandem)

> 🌐 **Language:** **English** | [🇺🇦 Українська](README.uk.md)

A lightweight Windows desktop AI support HUD built with **Python**, **PyQt6**, and the **Google Gemini API (`google-genai`)**. Designed to work standalone or in **live tandem** with [ai-support-copilot-toolkit](https://github.com/qoogi/ai-support-copilot-toolkit) — pulling your latest SOP Knowledge Base automatically and pushing escalations straight into the Cockpit's **Jira Ticket Builder** in 1 click.

## Key Features

- **Live Cockpit Studio Tandem (`config.py`, `ui_overlay.py`)**:
  - **Auto-Sync KB (`/api/prompt`)**: Automatically pulls your freshest compiled SOP Knowledge Base from `http://127.0.0.1:8765/api/prompt` on every request (falls back seamlessly to local `support_system_prompt.txt` if Cockpit Studio is offline).
  - **1-Click `🎫 Jira` Handoff (`/api/handoff`)**: Extracts escalation details (Department, Priority, Method/Amount, Ref/ARN/TxID, Summary, L1 Checks) from the active chat tab and sends them straight to Cockpit Studio's **Jira Ticket Builder** (or copies ready-to-paste **Jira Wiki Markup** when Cockpit is offline).
  - **1-Click `🌐` Cockpit Launcher**: Opens Cockpit Studio directly from the HUD.
- **Modern Dark HUD + Multi-Chat Tabs (`ui_overlay.py`)**:
  - Sleek dark slate & sky-blue PyQt6 interface aligned with Cockpit Studio.
  - Parallel **`Chat 1 / Chat 2 / +`** tabs with isolated multi-turn dialogue memory so Gemini continues long chats naturally without repeating greetings.
  - **Full EN / UA Interface Switcher** right in the HUD header (plus Settings & Tray localization) and an independent **`Reply: Auto / EN / UA`** customer reply language cycler + **`Copy 1` / `Copy 2`** clean plain-text buttons.
- **Gemini 3 / 4 Multimodal Streaming (`gemini_client.py`)**: Supports `gemini-3.8-flash`, `gemini-3.6-flash`, `gemini-3.1-pro-preview`, `gemini-4-hydrogen/neon/carbon`, or any custom model ID, streaming off the UI thread (`QThread`).
- **Local PII Redaction (`pii_masker.py`)**: Automatically masks sensitive data on-device via regex before any API call — covering emails, payment cards, phone numbers, IPv4 addresses, and crypto wallets/TxIDs.
- **Capture-Excluded Overlay (`stealth.py`)**: Uses Windows `SetWindowDisplayAffinity(WDA_EXCLUDEFROMCAPTURE)` so the HUD stays invisible in screen shares and recordings (OBS, Teams, Meet, Zoom).
- **Global Hotkeys (`hotkeys.py`)**:
  - `Ctrl + Shift + B` — Solve copied clipboard text (PII-safe)
  - `Ctrl + Shift + A` — Snip custom screen region
  - `Ctrl + Shift + C` — Copy clean Option 1 reply
  - `Ctrl + Shift + H` — Toggle HUD visibility

## Architecture

```text
ai-screen-copilot (Desktop PyQt6 HUD)  <── Live HTTP (127.0.0.1:8765) ──>  ai-support-copilot-toolkit
  ├── GET  /api/prompt   (auto-pulls synced SOP Knowledge Base)
  └── POST /api/handoff  (1-click send to Cockpit Jira Ticket Builder)

main.py            -> App entry point, wires hotkeys, capture, config, and HUD
capture.py         -> Full-screen & interactive region screenshot capture
pii_masker.py      -> On-device regex PII & crypto-identifier redaction
gemini_client.py   -> QThread worker streaming multimodal Gemini 3/4 responses
ui_overlay.py      -> Frameless PyQt6 HUD (multi-chat tabs, Copy 1/2, 🎫 Jira handoff)
ui_settings.py     -> Settings modal (API key, model, reply lang, Cockpit URL + Test)
stealth.py         -> Win32 WDA_EXCLUDEFROMCAPTURE display-affinity wrapper
config.py          -> Config persistence, Live Cockpit KB loader & Jira handoff client
```

## Quick Start (Windows 10/11)

1. Install **Python 3.11+**.
2. Launch with `run.bat` (creates `.venv` and installs `requirements.txt`):
   ```powershell
   .\run.bat
   ```
3. Open **Settings (⚙)** in the top bar, paste your free API key from [Google AI Studio](https://aistudio.google.com/apikey), and click **Test** next to **Cockpit URL** (`http://127.0.0.1:8765`) if running [ai-support-copilot-toolkit](https://github.com/qoogi/ai-support-copilot-toolkit) alongside it.

## Optional Standalone Build

Run `build_exe.bat` to bundle into a standalone Windows executable via PyInstaller.

## License

MIT
