from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from datetime import date, timedelta

from dateutil import parser

from gitlab_sync.config import Settings

from gitlab_sync.logging_config import setup_logging

from gitlab_sync.app.mirror_committer import mirror_commits
from gitlab_sync.app.activity_service import GitLabActivityService

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class BackfillRange:
    start: date
    end: date


def parse_backfill_range(start_date: str, end_date: str) -> BackfillRange:
    start = parser.parse(start_date).date()
    end = parser.parse(end_date).date()
    if end < start:
        raise ValueError("end_date must be >= start_date")
    return BackfillRange(start=start, end=end)


def expand_dates(backfill_range: BackfillRange) -> list[str]:
    check_dates: list[str] = []
    current = backfill_range.start
    while current <= backfill_range.end:
        check_dates.append(current.strftime("%Y-%m-%d"))
        current += timedelta(days=1)
    # Process oldest first
    check_dates.reverse()
    return check_dates


def run_backfill(
    settings: Settings,
    *,
    start_date: str,
    end_date: str,
    chunk_size: int = 5,
    sleep_seconds: float = 1.0,
) -> int:
    setup_logging(debug_mode=settings.debug_mode)
    logger.info("Starting GitLab backfill process")

    backfill_range = parse_backfill_range(start_date, end_date)
    check_dates = expand_dates(backfill_range)

    logger.info(f"Date range: {start_date} to {end_date}")
    logger.info(f"Processing {len(check_dates)} day(s)")

    service = GitLabActivityService(settings)
    commits_by_id: dict[str, dict] = {}

    for i in range(0, len(check_dates), chunk_size):
        chunk = check_dates[i : i + chunk_size]
        logger.info(
            "Processing chunk %s/%s: %s",
            i // chunk_size + 1,
            (len(check_dates) + chunk_size - 1) // chunk_size,
            ", ".join(chunk),
        )

        chunk_commits = service.get_commit_dicts_for_dates(chunk)
        if chunk_commits:
            for c in chunk_commits:
                commit_id = c.get("commit_id")
                if commit_id:
                    commits_by_id[commit_id] = c
            time.sleep(sleep_seconds)
        else:
            logger.info("No activity found for dates: %s", ", ".join(chunk))

    all_commits = list(commits_by_id.values())
    all_commits.sort(key=lambda x: x["timestamp"])

    if not all_commits:
        logger.info("No GitLab activity found for the entire date range")
        return 0

    logger.info("Total commits found across all dates: %s", len(all_commits))
    mirror_commits(all_commits, exact_messages=settings.exact_messages)
    logger.info("GitLab backfill completed successfully")
    return 0
