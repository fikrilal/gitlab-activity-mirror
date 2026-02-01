from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from gitlab_sync.config import Settings

from gitlab_sync.logging_config import setup_logging

from gitlab_sync.app.mirror_committer import mirror_commits
from gitlab_sync.app.activity_service import GitLabActivityService

logger = logging.getLogger(__name__)


def run_mirror(settings: Settings) -> int:
    # Keep logging behavior aligned with existing scripts for now.
    setup_logging(debug_mode=settings.debug_mode)

    jakarta_tz = timezone(timedelta(hours=7))
    now_jakarta = datetime.now(jakarta_tz)
    today = now_jakarta.strftime("%Y-%m-%d")
    yesterday = (now_jakarta - timedelta(days=1)).strftime("%Y-%m-%d")

    logger.info("Starting GitLab mirror process")
    logger.info(f"Checking dates: {today} and {yesterday} (Jakarta time)")
    logger.info(f"Current Jakarta time: {now_jakarta.strftime('%H:%M')}")
    logger.info(f"Mirroring exact commit messages: {settings.exact_messages}")

    service = GitLabActivityService(settings)
    commits = service.get_commit_dicts_for_dates([today, yesterday])
    if not commits:
        logger.info("No GitLab activity found for the checked dates")
        return 0

    mirror_commits(commits, exact_messages=settings.exact_messages)
    logger.info("GitLab mirroring completed successfully")
    return 0
