import logging
import re

SECRET_PATTERNS = [
    re.compile(r"(-----BEGIN [A-Z ]*PRIVATE KEY-----)[\s\S]*?(-----END [A-Z ]*PRIVATE KEY-----)"),
    re.compile(
        r"(?i)(password|passphrase|api_key|apikey|secret|token|authorization)\s*[:=]\s*['\"]?([^\s'\",;]+)"
    ),
    re.compile(r"\b(sk-[A-Za-z0-9_-]{12,}|AIza[A-Za-z0-9_-]{20,})\b"),
]


def redact_secrets(text: str) -> str:
    """Scrub private keys, passwords, API keys, and bearer tokens from log strings."""
    sanitized = text
    sanitized = SECRET_PATTERNS[0].sub(r"\1\n[REDACTED]\n\2", sanitized)
    sanitized = SECRET_PATTERNS[1].sub(r"\1=[REDACTED]", sanitized)
    sanitized = SECRET_PATTERNS[2].sub("[REDACTED_KEY]", sanitized)
    return sanitized


class SecretRedactionFilter(logging.Filter):
    """Logging filter that scrubs sensitive credentials before log emission."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_secrets(record.msg)
        if record.args:
            if isinstance(record.args, tuple):
                record.args = tuple(
                    redact_secrets(a) if isinstance(a, str) else a for a in record.args
                )
            elif isinstance(record.args, dict):
                record.args = {
                    k: redact_secrets(v) if isinstance(v, str) else v
                    for k, v in record.args.items()
                }
        return True


def configure_logging(debug: bool = False) -> None:
    level = logging.DEBUG if debug else logging.INFO
    handler = logging.StreamHandler()
    handler.addFilter(SecretRedactionFilter())
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s"))

    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level)
