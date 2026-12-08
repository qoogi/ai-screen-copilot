"""Configuration management for Screen Assistant."""

from __future__ import annotations

import json
import os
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
]

DEPRECATED_MODELS = {
    "gemini-2.5-flash",
    "gemini-2.0-flash",
}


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
    opacity: float = 0.92
    font_size: int = 11
    stealth_enabled: bool = True
    system_prompt: str = DEFAULT_SYSTEM_PROMPT
    kb_mode: bool = True
    kb_prompt_path: str = DEFAULT_KB_PROMPT_PATH
    mask_pii_enabled: bool = True
    disable_ctrl_tap_in_kb: bool = True
    window_x: int = 80
    window_y: int = 80
    window_width: int = 420
    window_height: int = 480


def load_effective_system_prompt(cfg: AppConfig) -> tuple[str, bool]:
    """Return (system_prompt, is_kb_loaded). Reads live from disk on every request."""
    if cfg.kb_mode and cfg.kb_prompt_path.strip():
        p = Path(cfg.kb_prompt_path.strip())
        if p.exists():
            try:
                content = p.read_text(encoding="utf-8").strip()
                if content:
                    return content, True
            except OSError:
                pass
    return cfg.system_prompt, False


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
    if changed:
        try:
            save_config(cfg)
        except OSError:
            pass

    # Fallback to environment variable if not saved in config yet
    if not cfg.api_key:
        env_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or ""
        if env_key:
            cfg.api_key = env_key.strip()

    return cfg


def save_config(cfg: AppConfig) -> None:
    path = get_config_path()
    path.write_text(json.dumps(asdict(cfg), indent=2, ensure_ascii=False), encoding="utf-8")
