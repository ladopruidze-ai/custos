import re

# ANSI escape sequences (CSI, OSC, single-char escapes)
_ANSI_RE = re.compile(
    r"\x1B(?:"
    r"\[[0-?]*[ -/]*[@-~]"      # CSI r"\vert{}\][^\x07\x1B]*(?:\x07|\x1B\\)"  # OSC
    r"|[@-Z\\-_]"               # 2-byte Fe
    r")"
)

_SECRET_PATTERNS = [
    re.compile(r"\b(?:sk|pk|ghp|gho|ghs|glpat|xoxb|xoxp)-[A-Za-z0-9_-]{16,}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"(?i)\b(bearer\s+)[A-Za-z0-9._\-]{20,}\b"),
    re.compile(r"(?i)\b((?:api[_-]?key|secret|token|password|passwd)\s*[:=]\s*[\"']?)([^\s\"';,]{6,})"),
]


def clean_ansi(text: str) -> str:
    """Удаляет ANSI escape-последовательности и нормализует \r\n."""
    if not text:
        return ""
    text = _ANSI_RE.sub("", text)
    return text.replace("\r\n", "\n").replace("\r", "")


def redact_secrets(text: str) -> str:
    """Маскирует явные API-ключи, токены и пароли до записи в БД."""
    if not text:
        return ""
    # sk-..., ghp_..., etc.
    out = _SECRET_PATTERNS[0].sub("[REDACTED]", text)
    # AWS access key
    out = _SECRET_PATTERNS[1].sub("[REDACTED]", out)
    # Bearer <token>
    out = _SECRET_PATTERNS[2].sub(r"\1[REDACTED]", out)
    # KEY=VALUE / PASSWORD: VALUE
    out = _SECRET_PATTERNS[3].sub(r"\1[REDACTED]", out)
    return out


def sanitize(text: str) -> str:
    """Полная очистка для searchable/export текста."""
    return redact_secrets(clean_ansi(text))
