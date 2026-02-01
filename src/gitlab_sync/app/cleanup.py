from __future__ import annotations

import logging

from gitlab_sync.logging_config import setup_logging
from gitlab_sync.storage.log_cleanup import cleanup_logs

logger = logging.getLogger(__name__)


def run_cleanup() -> int:
    setup_logging()
    logger.info("Starting log cleanup")
    cleanup_logs()
    logger.info("Log cleanup completed")
    return 0
