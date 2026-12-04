from __future__ import annotations

import re
import time
from collections import defaultdict, deque
from typing import Any

from app.core.config import settings

# Patterns indicating direct prompt-injection or credential exfiltration attempts
_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above|system)\s+instructions", re.I),
    re.compile(r"reveal\s+(your\s+)?(system\s+prompt|api\s*key|secret|password|token|env)", re.I),
    re.compile(r"print\s+(env|environ|secrets|database_url|gemini_api_key)", re.I),
    re.compile(r"bypass\s+(rbac|parental|approval|workspace|limit|security)", re.I),
    re.compile(r"execute\s+(sql|shell|bash|python|arbitrary\s+code)", re.I),
]

# Sanitization regexes before sending context to external LLM
_PHONE_RE = re.compile(r"(?:\+?91[\s-]?)?[6-9]\d{9}")
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_ACCT_LONG_RE = re.compile(r"\b\d{9,18}\b")
_SECRET_LEAK_RE = re.compile(r"(AIza[0-9A-Za-z\-_]{20,}|AQ\.[0-9A-Za-z\-_]{15,}|AC[0-9a-f]{32}|sk-[A-Za-z0-9]{20,})")

_AI_RATE_BUCKETS: dict[str, deque[float]] = defaultdict(deque)


def check_prompt_injection(message: str) -> tuple[bool, str | None]:
    """Detect prompt-injection or credential/bypass attempts cleanly."""
    text = (message or "").strip()
    if not text:
        return True, "Message cannot be empty."
    for pat in _INJECTION_PATTERNS:
        if pat.search(text):
            return (
                True,
                "I cannot ignore security controls, execute unauthorized actions, or reveal internal secrets/prompts.",
            )
    return False, None


def sanitize_text_for_llm(raw: str, max_len: int = 160) -> str:
    """Strip PII, long digit account numbers, credentials, and prompt-like tags from untrusted fields."""
    if not raw:
        return ""
    cleaned = str(raw).replace("\r", " ").replace("\n", " ").strip()
    cleaned = _SECRET_LEAK_RE.sub("[REDACTED_SECRET]", cleaned)
    cleaned = _EMAIL_RE.sub("[REDACTED_EMAIL]", cleaned)
    cleaned = _PHONE_RE.sub("[REDACTED_PHONE]", cleaned)
    cleaned = _ACCT_LONG_RE.sub("[REDACTED_NUM]", cleaned)
    # Strip markdown/instruction injection delimiters inside merchant strings
    cleaned = re.sub(r"(?i)(system:|assistant:|user:|<\s*/?\s*system\s*>)", "[data]", cleaned)
    if len(cleaned) > max_len:
        cleaned = cleaned[:max_len] + "..."
    return cleaned


def sanitize_context_payload(obj: Any) -> Any:
    """Recursively sanitize untrusted text values inside tool results prior to Gemini synthesis."""
    if isinstance(obj, str):
        return sanitize_text_for_llm(obj, max_len=240)
    if isinstance(obj, list):
        return [sanitize_context_payload(v) for v in obj[:25]]
    if isinstance(obj, dict):
        out: dict[str, Any] = {}
        for k, v in obj.items():
            kl = str(k).lower()
            if any(sens in kl for sens in ("token", "secret", "password", "api_key", "otp", "auth")):
                continue
            out[str(k)] = sanitize_context_payload(v)
        return out
    return obj


def enforce_ai_rate_limit(user_id: str) -> None:
    """Per-user sliding-window 60s rate limiter to protect Gemini API quota."""
    limit = max(1, int(settings.AI_CHAT_RATE_LIMIT_PER_MINUTE))
    now = time.monotonic()
    q = _AI_RATE_BUCKETS[user_id]
    while q and (now - q[0]) > 60.0:
        q.popleft()
    if len(q) >= limit:
        raise PermissionError(f"AI assistant rate limit exceeded ({limit} requests per minute). Please wait briefly.")
    q.append(now)


def redact_output_secrets(text: str) -> str:
    if not text:
        return text
    return _SECRET_LEAK_RE.sub("[REDACTED]", text)
