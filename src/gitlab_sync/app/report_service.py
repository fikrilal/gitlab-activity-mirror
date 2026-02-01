from __future__ import annotations

import calendar
import glob
import json
import logging
import os
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ReportPaths:
    main_log: Path = Path("gitlab_mirror_log.md")
    archive_glob: str = "logs/gitlab_mirror_log_*.md"
    report_json: Path = Path("reports/activity_report.json")
    report_md: Path = Path("reports/activity_summary.md")


def get_log_files(paths: ReportPaths) -> list[Path]:
    files: list[Path] = []
    if paths.main_log.exists():
        files.append(paths.main_log)
    files.extend(Path(p) for p in sorted(glob.glob(paths.archive_glob)))
    return files


def parse_log_files(log_files: list[Path]) -> list[dict[str, Any]]:
    def parse_row(row: str) -> list[str]:
        row = row.strip()
        if not row.startswith("|"):
            return []
        return [cell.strip() for cell in row.strip("|").split("|")]

    commits_by_key: dict[str, dict[str, Any]] = {}

    for log_file in log_files:
        try:
            lines = log_file.read_text(encoding="utf-8").splitlines()
        except Exception as exc:
            logger.warning("Failed to read log file %s: %s", log_file, exc)
            continue

        header_index = -1
        header_has_commit_id = False
        for i, line in enumerate(lines):
            if "| Date | Time | Commit Message | Commit ID | Original/Mirror |" in line:
                header_index = i
                header_has_commit_id = True
                break
            if "| Date | Time | Commit Message | Original/Mirror |" in line:
                header_index = i
                break

        if header_index == -1:
            continue

        for line in lines[header_index + 2 :]:
            if not line.startswith("|"):
                continue

            cells = parse_row(line)
            if header_has_commit_id:
                if len(cells) < 5:
                    continue
                date_str = cells[0]
                time_str = cells[1]
                origin = cells[-1]
                commit_id = cells[-2]
                message = " | ".join(cells[2:-2]).strip() if len(cells) > 5 else cells[2].strip()
            else:
                if len(cells) < 4:
                    continue
                date_str = cells[0]
                time_str = cells[1]
                origin = cells[-1]
                commit_id = "N/A"
                message = " | ".join(cells[2:-1]).strip() if len(cells) > 4 else cells[2].strip()

            try:
                date_obj = datetime.strptime(date_str, "%Y-%m-%d")
            except ValueError:
                continue

            if commit_id and commit_id != "N/A":
                key = f"commit_id:{commit_id}"
            else:
                key = f"row:{date_str}:{time_str}:{message}"

            commits_by_key[key] = {
                "date": date_str,
                "time": time_str,
                "message": message,
                "commit_id": commit_id,
                "origin": origin,
                "year": date_obj.year,
                "month": date_obj.month,
                "day": date_obj.day,
                "weekday": date_obj.weekday(),
            }

    commits = list(commits_by_key.values())
    logger.info("Found %s total commits across %s log file(s)", len(commits), len(log_files))
    return commits


def generate_monthly_summary(commits: list[dict[str, Any]]) -> dict[str, Any]:
    monthly_counts: dict[str, int] = defaultdict(int)

    for commit in commits:
        key = f"{commit['year']}-{commit['month']:02d}"
        monthly_counts[key] += 1

    sorted_months = sorted(monthly_counts.keys())
    return {
        "labels": [
            f"{k.split('-')[0]}-{calendar.month_abbr[int(k.split('-')[1])]}" for k in sorted_months
        ],
        "data": [monthly_counts[k] for k in sorted_months],
    }


def generate_weekday_summary(commits: list[dict[str, Any]]) -> dict[str, Any]:
    weekday_counts: Counter[int] = Counter()
    for commit in commits:
        weekday_counts[int(commit["weekday"])] += 1

    weekday_names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    return {"labels": weekday_names, "data": [weekday_counts[i] for i in range(7)]}


def generate_commit_types(commits: list[dict[str, Any]]) -> dict[str, Any]:
    type_counts: Counter[str] = Counter()

    patterns = {
        "feat": r"feat(\(.*?\))?:",
        "fix": r"fix(\(.*?\))?:",
        "chore": r"chore(\(.*?\))?:",
        "docs": r"docs(\(.*?\))?:",
        "style": r"style(\(.*?\))?:",
        "refactor": r"refactor(\(.*?\))?:",
        "test": r"test(\(.*?\))?:",
        "build": r"build(\(.*?\))?:",
        "ci": r"ci(\(.*?\))?:",
        "perf": r"perf(\(.*?\))?:",
    }

    for commit in commits:
        msg = str(commit["message"]).lower()
        matched = False
        for commit_type, pattern in patterns.items():
            if re.search(pattern, msg):
                type_counts[commit_type] += 1
                matched = True
                break
        if not matched:
            type_counts["other"] += 1

    sorted_types = sorted(type_counts.items(), key=lambda x: x[1], reverse=True)
    return {"labels": [t for t, _ in sorted_types], "data": [c for _, c in sorted_types]}


def generate_report(*, paths: ReportPaths | None = None) -> None:
    paths = paths or ReportPaths()

    os.makedirs(paths.report_json.parent, exist_ok=True)

    log_files = get_log_files(paths)
    commits = parse_log_files(log_files)
    if not commits:
        raise RuntimeError("No commits found in log files")

    monthly_summary = generate_monthly_summary(commits)
    weekday_summary = generate_weekday_summary(commits)
    commit_types = generate_commit_types(commits)

    min_date = min(commits, key=lambda c: c["date"])["date"]
    max_date = max(commits, key=lambda c: c["date"])["date"]
    date_range = f"{min_date} to {max_date}"

    report = {
        "total_commits": len(commits),
        "date_range": date_range,
        "monthly_summary": monthly_summary,
        "weekday_summary": weekday_summary,
        "commit_types": commit_types,
        "generated_at": datetime.now().isoformat(),
    }

    paths.report_json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    text_report = f"""# GitLab Activity Summary

## Overview
- Total commits: {len(commits)}
- Date range: {date_range}
- Report generated: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}

## Monthly Activity
{", ".join([f"{label}: {count}" for label, count in zip(monthly_summary["labels"], monthly_summary["data"])])}

## Weekday Distribution
{", ".join([f"{label}: {count}" for label, count in zip(weekday_summary["labels"], weekday_summary["data"])])}

## Commit Types
{", ".join([f"{label}: {count}" for label, count in zip(commit_types["labels"], commit_types["data"])])}
"""
    paths.report_md.write_text(text_report, encoding="utf-8")
