"""Configuration management & Live Cockpit Tandem helpers for AI Screen Copilot."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path

OLD_DEFAULT_SYSTEM_PROMPT = (
    "You are a concise, expert English-speaking personal assistant.\n"
    "Analyze the provided screenshot, identify the English question, prompt, or problem "
    "shown on screen, and provide a clear, accurate, direct answer in English.\n"
    "- Put the direct answer first.\n"
    "- For multiple-choice questions, state the correct option clearly with a brief explanation.\n"
    "- For coding or technical questions, provide clean working code and a concise explanation.\n"
    "- For open-ended or discussion questions, give a well-structured answer with key talking points.\n"
    "- Use clean Markdown formatting (short paragraphs, bullet points, bold key terms). "
    "Avoid unnecessary filler."
)

DEFAULT_SYSTEM_PROMPT = (
    "You are a helpful personal assistant answering in clear, simple English (B2 Upper-Intermediate level).\n"
    "Look at the provided screenshot, find the English question or problem, and give a direct, easy-to-read answer.\n"
    "- Use natural, everyday B2-level English: simple words and short, clear sentences.\n"
    "- Avoid rare, overly formal, academic, or complex C2 vocabulary.\n"
    "- Put the direct answer first and keep it concise so it fits in a small window.\n"
    "- For multiple-choice questions, state the correct option clearly with a short, simple reason why.\n"
    "- For coding or technical questions, give clean working code and a brief plain-English explanation.\n"
    "- For open-ended questions, give a natural, conversational answer with short bullet points.\n"
    "- Use clean Markdown (short paragraphs, bullet points, bold key terms). No filler."
)

AVAILABLE_MODELS = [
    "gemini-3.5-flash-lite",
    "gemini-3.5-flash",
    "gemini-3.5-pro",
    "gemini-3.8-flash",
    "gemini-3.6-flash",
    "gemini-3.1-pro-preview",
    "gemini-4-hydrogen",
    "gemini-4-neon",
    "gemini-4-carbon",
    "gemini-2.5-flash",
]

DEPRECATED_MODELS = {
    "gemini-2.0-flash",
}

DEFAULT_COCKPIT_URL = "http://127.0.0.1:8765"

DEFAULT_KB_PROMPT_PATH = str(
    Path(__file__).resolve().parent.parent
    / "ai-support-copilot-toolkit"
    / "hotkeys"
    / "support_system_prompt.txt"
)


@dataclass
class AppConfig:
    api_key: str = ""
    model: str = "gemini-3.5-flash-lite"
    opacity: float = 0.94
    font_size: int = 11
    stealth_enabled: bool = True
    system_prompt: str = DEFAULT_SYSTEM_PROMPT
    kb_mode: bool = True
    live_cockpit_sync: bool = True
    cockpit_url: str = DEFAULT_COCKPIT_URL
    kb_prompt_path: str = DEFAULT_KB_PROMPT_PATH
    ui_lang: str = "en"  # "en" | "uk"
    reply_lang: str = "auto"  # "auto" | "en" | "uk"
    mask_pii_enabled: bool = True
    disable_ctrl_tap_in_kb: bool = True
    window_x: int = 80
    window_y: int = 80
    window_width: int = 460
    window_height: int = 540


def fetch_live_cockpit_prompt(cockpit_url: str, timeout: float = 0.8) -> str | None:
    """Pull the latest auto-synced Knowledge Base prompt directly from Cockpit Studio."""
    base = (cockpit_url or "").strip().rstrip("/")
    if not base:
        return None
    try:
        req = urllib.request.Request(f"{base}/api/prompt", method="GET")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status == 200:
                text = resp.read().decode("utf-8").strip()
                if text:
                    return text
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return None
    return None


def send_escalation_to_cockpit(cockpit_url: str, payload: dict, timeout: float = 1.5) -> bool:
    """Push an escalation ticket payload to Cockpit Studio's Jira Ticket Builder."""
    base = (cockpit_url or "").strip().rstrip("/")
    if not base:
        return False
    try:
        req = urllib.request.Request(
            f"{base}/api/handoff",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status == 200
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return False


def load_effective_system_prompt(cfg: AppConfig) -> tuple[str, str]:
    """Return (system_prompt, source_tag) where source_tag is 'live' | 'file' | 'default'."""
    if cfg.kb_mode:
        if cfg.live_cockpit_sync and cfg.cockpit_url.strip():
            live_prompt = fetch_live_cockpit_prompt(cfg.cockpit_url)
            if live_prompt:
                return live_prompt, "live"

        if cfg.kb_prompt_path.strip():
            p = Path(cfg.kb_prompt_path.strip())
            if p.exists():
                try:
                    content = p.read_text(encoding="utf-8").strip()
                    if content:
                        return content, "file"
                except OSError:
                    pass
    return cfg.system_prompt, "default"


def get_config_path() -> Path:
    appdata = os.environ.get("APPDATA")
    candidates = []
    if appdata:
        candidates.append(Path(appdata) / "ScreenAssistant")
    candidates.append(Path(__file__).resolve().parent)

    for base in candidates:
        try:
            base.mkdir(parents=True, exist_ok=True)
            return base / "config.json"
        except OSError:
            continue
    return Path("config.json")


def load_config() -> AppConfig:
    path = get_config_path()
    cfg = AppConfig()
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            for key, value in data.items():
                if hasattr(cfg, key):
                    setattr(cfg, key, value)
        except (OSError, json.JSONDecodeError):
            pass

    changed = False
    if cfg.model in DEPRECATED_MODELS:
        cfg.model = "gemini-3.5-flash-lite"
        changed = True
    if cfg.system_prompt.strip() == OLD_DEFAULT_SYSTEM_PROMPT.strip():
        cfg.system_prompt = DEFAULT_SYSTEM_PROMPT
        changed = True
    if cfg.ui_lang not in ("en", "uk"):
        cfg.ui_lang = "en"
        changed = True
    if cfg.reply_lang not in ("auto", "en", "uk"):
        cfg.reply_lang = "auto"
        changed = True
    if changed:
        try:
            save_config(cfg)
        except OSError:
            pass

    if not cfg.api_key:
        env_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or ""
        if env_key:
            cfg.api_key = env_key.strip()

    return cfg


def save_config(cfg: AppConfig) -> None:
    path = get_config_path()
    path.write_text(json.dumps(asdict(cfg), indent=2, ensure_ascii=False), encoding="utf-8")
