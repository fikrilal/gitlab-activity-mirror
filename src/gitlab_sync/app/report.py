from __future__ import annotations

import logging

from gitlab_sync.logging_config import setup_logging
from gitlab_sync.app.report_service import generate_report

logger = logging.getLogger(__name__)


def run_report() -> int:
    setup_logging()
    logger.info("Generating report")
    generate_report()
    logger.info("Report generation completed")
    return 0
