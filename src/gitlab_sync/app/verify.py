from __future__ import annotations

import json
import logging
import os
import re
import subprocess
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from gitlab_sync.adapters.gitlab_client import GitLabClient

from gitlab_sync.logging_config import setup_logging

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class VerificationPaths:
    workflows: tuple[Path, ...] = (
        Path(".github/workflows/mirror-gitlab.yml"),
        Path(".github/workflows/backfill.yml"),
        Path(".github/workflows/single_day_backfill.yml"),
        Path(".github/workflows/date_list_backfill.yml"),
        Path(".github/workflows/cleanup_log.yml"),
        Path(".github/workflows/generate_report.yml"),
        Path(".github/workflows/verify_system.yml"),
    )
    main_log: Path = Path("gitlab_mirror_log.md")
    report_dir: Path = Path("reports")


def check_environment_variables() -> bool:
    required_vars = ["GITLAB_TOKEN", "GITLAB_USERNAME"]
    missing = [var for var in required_vars if not os.environ.get(var)]
    if missing:
        logger.error("Missing required environment variables: %s", ", ".join(missing))
        return False
    logger.info("All required environment variables are set")
    return True


def check_workflow_files(paths: VerificationPaths) -> bool:
    missing = [str(path) for path in paths.workflows if not path.exists()]
    if missing:
        logger.error("Missing required workflow files: %s", ", ".join(missing))
        return False
    logger.info("All required workflow files exist")
    return True


def check_log_file(paths: VerificationPaths) -> tuple[bool, int]:
    if not paths.main_log.exists():
        logger.error("Log file does not exist: %s", paths.main_log)
        return False, 0

    try:
        lines = paths.main_log.read_text(encoding="utf-8").splitlines()
    except Exception as exc:
        logger.error("Failed to read log file %s: %s", paths.main_log, exc)
        return False, 0

    header = "| Date | Time | Commit Message | Commit ID | Original/Mirror |"
    try:
        header_index = lines.index(header)
    except ValueError:
        logger.error("Log file does not have the correct header")
        return False, 0

    count = 0
    for line in lines[header_index + 2 :]:
        if not line.startswith("|"):
            continue
        if line.startswith("|------"):
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if len(cells) < 5:
            continue

        date_str, time_str = cells[0], cells[1]
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", date_str):
            continue
        if not re.match(r"^\d{2}:\d{2}:\d{2}$", time_str):
            continue
        count += 1

    if count <= 0:
        logger.warning("Log file does not have any entries")
        return True, 0

    logger.info("Log file exists with %s entries", count)
    return True, count


def test_gitlab_api() -> bool:
    if not check_environment_variables():
        return False

    token = os.environ.get("GITLAB_TOKEN", "")
    username = os.environ.get("GITLAB_USERNAME", "")

    logger.info("Testing GitLab API connection")
    client = GitLabClient(token)
    user = client.get_user_by_username(username)
    if not user or "id" not in user:
        logger.error("Failed to resolve GitLab user '%s'", username)
        return False

    logger.info("GitLab API connection test passed (user id: %s)", user["id"])
    return True


def check_git_configuration() -> bool:
    try:
        name_result = subprocess.run(
            ["git", "config", "user.name"],
            capture_output=True,
            text=True,
            check=False,
        )
        email_result = subprocess.run(
            ["git", "config", "user.email"],
            capture_output=True,
            text=True,
            check=False,
        )
    except Exception as exc:
        logger.error("Error checking Git configuration: %s", exc)
        return False

    name = name_result.stdout.strip()
    email = email_result.stdout.strip()

    if name_result.returncode != 0 or not name:
        logger.error("Git user name is not configured")
        return False
    if email_result.returncode != 0 or not email:
        logger.error("Git user email is not configured")
        return False

    logger.info("Git is configured with user: %s, email: %s", name, email)
    return True


def generate_verification_report(
    *,
    paths: VerificationPaths | None = None,
) -> bool:
    paths = paths or VerificationPaths()

    logger.info("Starting system verification")

    verification_results: dict[str, Any] = {
        "timestamp": datetime.now().isoformat(),
        "checks": {},
    }

    verification_results["checks"]["environment_variables"] = check_environment_variables()
    verification_results["checks"]["workflow_files"] = check_workflow_files(paths)
    log_check, num_entries = check_log_file(paths)
    verification_results["checks"]["log_file"] = log_check
    verification_results["log_entries"] = num_entries
    verification_results["checks"]["gitlab_api"] = test_gitlab_api()
    verification_results["checks"]["git_configuration"] = check_git_configuration()

    all_passed = all(bool(v) for v in verification_results["checks"].values())
    verification_results["status"] = "PASS" if all_passed else "FAIL"

    paths.report_dir.mkdir(parents=True, exist_ok=True)
    report_file = paths.report_dir / f"verification_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    report_file.write_text(json.dumps(verification_results, indent=2) + "\n", encoding="utf-8")

    logger.info("Verification report saved to %s", report_file)
    logger.info("Verification status: %s", verification_results["status"])
    for check, result in verification_results["checks"].items():
        logger.info("  %s: %s", check, "PASS" if result else "FAIL")

    return all_passed


def run_verify() -> int:
    setup_logging()
    ok = generate_verification_report()
    return 0 if ok else 1
