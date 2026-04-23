from __future__ import annotations

import logging
import re
from typing import Any

from .config import get_settings

_TOKEN_PATTERN = re.compile(
    r"(Bearer\s+[A-Za-z0-9._\-]+|pat-[a-z0-9\-]+|ya29\.[A-Za-z0-9._\-]+|"
    r"1//[A-Za-z0-9._\-]+|gAAAAA[A-Za-z0-9._\-=]+)"
)


class TokenMaskingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = _TOKEN_PATTERN.sub("***", record.msg)
        if record.args:
            record.args = tuple(_mask(a) for a in record.args)
        return True


def _mask(value: Any) -> Any:
    if isinstance(value, str):
        return _TOKEN_PATTERN.sub("***", value)
    return value


_configured = False


def configure_logging() -> None:
    global _configured
    if _configured:
        return
    settings = get_settings()
    level = logging.DEBUG if settings.debug else logging.INFO
    handler = logging.StreamHandler()
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    )
    handler.addFilter(TokenMaskingFilter())
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level)
    logging.getLogger("googleapiclient.discovery_cache").setLevel(logging.ERROR)
    _configured = True


def get_logger(name: str) -> logging.Logger:
    configure_logging()
    return logging.getLogger(name)
