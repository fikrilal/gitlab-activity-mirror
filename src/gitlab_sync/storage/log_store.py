from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def sanitize_markdown_table_cell(value: str) -> str:
    if value is None:
        return ""
    value = str(value)
    value = value.replace("\r\n", "\n").replace("\r", "\n")
    value = value.replace("\n", " ").strip()
    # Prevent breaking the markdown table structure.
    value = value.replace("|", "&#124;")
    return value


def _find_header_separator_index(lines: list[str]) -> int:
    for i, line in enumerate(lines):
        if "|------|------|---------------|-----------|------------------|" in line:
            return i

    for i, line in enumerate(lines):
        if line.startswith("|----"):
            return i

    return -1


def _ensure_log_header(path: Path, *, title: str, intro: str) -> None:
    if path.exists():
        return

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "\n".join(
            [
                title,
                "",
                intro,
                "",
                "| Date | Time | Commit Message | Commit ID | Original/Mirror |",
                "|------|------|---------------|-----------|------------------|",
                "",
            ]
        ),
        encoding="utf-8",
    )


def update_activity_log(commit: dict[str, Any], log_file: str = "gitlab_mirror_log.md") -> str:
    """Append a row to the current-month log or the appropriate archive log.

    Returns the path of the log file that was modified (main log or monthly archive).
    """
    timestamp = commit["timestamp"]
    dt = datetime.fromisoformat(str(timestamp).replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)

    date_str = dt.strftime("%Y-%m-%d")
    time_str = dt.strftime("%H:%M:%S")
    commit_id = str(commit.get("commit_id", "N/A") or "N/A")
    safe_message = sanitize_markdown_table_cell(commit.get("message", ""))

    current_month_start = datetime.now(tz=dt.tzinfo).replace(
        day=1, hour=0, minute=0, second=0, microsecond=0
    )
    commit_month_start = dt.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    if commit_month_start < current_month_start:
        archive_path = Path("logs") / f"gitlab_mirror_log_{dt.strftime('%Y_%m')}.md"
        _ensure_log_header(
            archive_path,
            title=f"# GitLab Activity Mirror Log - {dt.strftime('%B %Y')}",
            intro="This file contains archived GitLab activity for this month.",
        )
        target_path = archive_path
    else:
        target_path = Path(log_file)
        _ensure_log_header(
            target_path,
            title="# GitLab Activity Mirror Log",
            intro="This file contains a log of all mirrored GitLab activity for the current month.",
        )

    lines = target_path.read_text(encoding="utf-8").splitlines(keepends=True)
    separator_index = _find_header_separator_index(lines)

    new_entry = f"| {date_str} | {time_str} | {safe_message} | {commit_id} | Original |\n"
    if separator_index != -1:
        lines.insert(separator_index + 1, new_entry)
        target_path.write_text("".join(lines), encoding="utf-8")
    else:
        with target_path.open("a", encoding="utf-8") as f:
            f.write(new_entry)

    return str(target_path)
