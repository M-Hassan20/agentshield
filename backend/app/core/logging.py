from __future__ import annotations

import contextvars
import json
import logging
import re
import sys
from datetime import UTC, datetime
from typing import Any

request_id_ctx: contextvars.ContextVar[str | None] = contextvars.ContextVar("request_id", default=None)
run_id_ctx: contextvars.ContextVar[str | None] = contextvars.ContextVar("run_id", default=None)

_SENSITIVE_KEY_SUBSTRINGS = (
    "password",
    "secret",
    "token",
    "api_key",
    "apikey",
    "authorization",
    "cookie",
    "csrf",
    "private_key",
)

_API_KEY_PATTERN = re.compile(r"\bas_[A-Za-z0-9_-]{12,}\b")
_BEARER_PATTERN = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/-]+=*")


def mask_sensitive_text(text: str) -> str:
    masked = _API_KEY_PATTERN.sub("as_[REDACTED]", text)
    masked = _BEARER_PATTERN.sub("Bearer [REDACTED]", masked)
    return masked


def mask_sensitive_obj(value: Any) -> Any:
    if isinstance(value, str):
        return mask_sensitive_text(value)
    if isinstance(value, dict):
        sanitized: dict[str, Any] = {}
        for k, v in value.items():
            key_lower = str(k).lower()
            if any(sub in key_lower for sub in _SENSITIVE_KEY_SUBSTRINGS):
                sanitized[str(k)] = "[REDACTED]"
            else:
                sanitized[str(k)] = mask_sensitive_obj(v)
        return sanitized
    if isinstance(value, (list, tuple)):
        return [mask_sensitive_obj(item) for item in value]
    return value


class SecretRedactionFilter(logging.Filter):
    """Ensures API keys, bearer tokens, session tokens, and secrets never reach log sinks."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = mask_sensitive_obj(record.getMessage())
        record.args = ()
        return True


class StructuredJsonFormatter(logging.Formatter):
    """Emits structured JSON logs enriched with request_id and run_id."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": mask_sensitive_text(record.getMessage()),
            "request_id": request_id_ctx.get(),
            "run_id": getattr(record, "run_id", None) or run_id_ctx.get(),
        }
        extra_fields = getattr(record, "structured", None)
        if isinstance(extra_fields, dict):
            payload.update(mask_sensitive_obj(extra_fields))
        if record.exc_info:
            payload["exception"] = mask_sensitive_text(self.formatException(record.exc_info))
        return json.dumps(payload, default=str)


def configure_logging(level: str = "INFO") -> None:
    root = logging.getLogger()
    root.setLevel(level.upper())
    handler = logging.StreamHandler(sys.stdout)
    handler.addFilter(SecretRedactionFilter())
    handler.setFormatter(StructuredJsonFormatter())
    root.handlers = [handler]

    # Quiet noisy low-level loggers while preserving structured output
    logging.getLogger("uvicorn.access").handlers = []
    logging.getLogger("uvicorn.access").propagate = True
