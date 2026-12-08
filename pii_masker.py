"""Local regex-based PII masker executed before sending text to Gemini API."""

from __future__ import annotations

import re

_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    # Emails
    (re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "[EMAIL]"),
    # EVM TxIDs (0x + 64 hex)
    (re.compile(r"\b0x[a-fA-F0-9]{64}\b"), "[TXID]"),
    # Generic 64-hex TxIDs (BTC / TRON / XRP / LTC)
    (re.compile(r"\b[a-fA-F0-9]{64}\b"), "[TXID]"),
    # Solana Base58 TxIDs (84-90 chars)
    (re.compile(r"\b[1-9A-HJ-NP-Za-km-z]{84,90}\b"), "[TXID]"),
    # EVM wallet addresses (0x + 40 hex)
    (re.compile(r"\b0x[a-fA-F0-9]{40}\b"), "[WALLET]"),
    # TRON addresses (T + 33 Base58)
    (re.compile(r"\bT[1-9A-HJ-NP-Za-km-z]{33}\b"), "[WALLET]"),
    # Bitcoin addresses (bc1 / 1 / 3)
    (re.compile(r"\b(?:bc1[a-zA-HJ-NP-Z0-9]{25,59}|[13][a-km-zA-HJ-NP-Z1-9]{25,34})\b"), "[WALLET]"),
    # TON addresses (EQ / UQ)
    (re.compile(r"\b(?:EQ|UQ)[A-Za-z0-9_-]{46}\b"), "[WALLET]"),
    # XRP addresses (r...)
    (re.compile(r"\br[1-9A-HJ-NP-Za-km-z]{24,34}\b"), "[WALLET]"),
    # Credit/debit card numbers (13-19 digits with optional spaces/hyphens)
    (re.compile(r"\b(?:\d[ -]*?){13,19}\b"), "[CARD]"),
    # International phone numbers (+ followed by 9-15 digits/separators)
    (re.compile(r"\+\d[\d\s\-()]{8,16}\d"), "[PHONE]"),
    # IPv4 addresses
    (re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"), "[IP]"),
]


def mask_pii(text: str) -> tuple[str, int]:
    """Return (masked_text, total_redactions) without leaving the local machine."""
    total = 0
    masked = text
    for pattern, token in _PATTERNS:
        masked, count = pattern.subn(token, masked)
        total += count
    return masked, total
