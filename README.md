# AI Screen Copilot (Gemini Vision + Local PII Masking)

A lightweight Windows desktop AI assistant built with **Python**, **PyQt6**, and the **Google Gemini API (`google-genai`)**. It captures full-screen or user-selected regions, masks sensitive PII locally before any API call, and streams formatted Markdown answers in an always-on-top overlay with multi-turn follow-up context and hot-reloaded knowledge-base prompts.

## Key Features

- **Multimodal Vision & Streaming (`gemini_client.py`)**: Sends screenshots and follow-up text to Google Gemini models off the UI thread (`QThread`) with real-time chunk streaming and conversation memory.
- **Local PII Redaction (`pii_masker.py`)**: Automatically masks sensitive data on-device via regex before sending prompts to the LLM — covering emails, payment cards, phone numbers, IPv4 addresses, and crypto wallet addresses / TxIDs (EVM, BTC, TRON, Solana, TON, XRP).
- **Live Knowledge-Base Mode (`config.py`)**: Optionally hot-reloads an external system-prompt / SOP file on every request (pairs cleanly with [ai-support-copilot-toolkit](../ai-support-copilot-toolkit)).
- **Capture-Excluded Overlay (`stealth.py`, `ui_overlay.py`)**: Uses Windows `SetWindowDisplayAffinity(WDA_EXCLUDEFROMCAPTURE)` so the assistant HUD stays out of screen recordings and demos (OBS, Teams, Meet, Zoom).
- **Global Hotkeys (`hotkeys.py`)**:
  - `Ctrl` (short tap) — capture active screen (optional in KB mode)
  - `Ctrl + Shift + A` — snip custom screen region
  - `Ctrl + Shift + H` — toggle overlay visibility
  - `Ctrl + Shift + C` — copy latest response to clipboard

## Architecture

```text
main.py            -> App entry point, wires hotkeys, capture, config, and HUD
capture.py         -> Full-screen & interactive region screenshot capture
pii_masker.py      -> On-device regex PII & crypto-identifier redaction
gemini_client.py   -> QThread worker streaming multimodal Google Gemini responses
ui_overlay.py      -> Always-on-top PyQt6 Markdown HUD with multi-tab history
ui_settings.py     -> Settings modal (API key, model, opacity, PII & KB toggles)
stealth.py         -> Win32 WDA_EXCLUDEFROMCAPTURE display-affinity wrapper
config.py          -> Dataclass config persistence & live KB prompt loader
```

## Quick Start (Windows 10/11)

1. Install **Python 3.11+**.
2. Copy `config.example.json` or launch directly with `run.bat` (creates `.venv` and installs `requirements.txt`):
   ```powershell
   .\run.bat
   ```
3. Open **Settings (⚙)** in the top bar and paste your API key from [Google AI Studio](https://aistudio.google.com/apikey).

## Optional Standalone Build

Run `build_exe.bat` to bundle into a standalone Windows executable via PyInstaller.

## License

MIT
