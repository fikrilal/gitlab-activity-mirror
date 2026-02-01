from __future__ import annotations

import logging
import os
import sys
from datetime import datetime


def setup_logging(*, debug_mode: bool | None = None) -> logging.Logger:
    if debug_mode is None:
        debug_mode = os.environ.get("DEBUG_MODE", "false").lower() == "true"

    log_level = logging.DEBUG if debug_mode else logging.INFO

    os.makedirs("logs", exist_ok=True)

    handlers = [
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(f"logs/gitlab_mirror_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"),
    ]

    logging.basicConfig(
        level=log_level,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        handlers=handlers,
    )

    root_logger = logging.getLogger()
    root_logger.info("Logging initialized at %s", datetime.now().isoformat())
    root_logger.info("Debug mode: %s", "ON" if debug_mode else "OFF")
    return root_logger
