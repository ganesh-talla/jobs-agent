"""Configure logging so app + LLM lines reliably appear in the uvicorn terminal."""

from __future__ import annotations

import logging
import sys
from typing import Optional

# All application loggers use the `app.*` prefix (matches package name).
_APP_ROOT = "app"
_HANDLER_MARKER = "_jobs_agent_stderr_handler"


def configure_logging(level: Optional[int] = None) -> None:
    if level is None:
        level = logging.INFO

    fmt = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-5s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    app_root = logging.getLogger(_APP_ROOT)
    app_root.setLevel(level)

    if not any(getattr(h, _HANDLER_MARKER, False) for h in app_root.handlers):
        h = logging.StreamHandler(sys.stderr)
        h.setFormatter(fmt)
        setattr(h, _HANDLER_MARKER, True)
        app_root.addHandler(h)

    # Do not double-emit to uvicorn's root (different format); keep app output unified.
    app_root.propagate = False

    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    logging.getLogger("openai").setLevel(logging.WARNING)
