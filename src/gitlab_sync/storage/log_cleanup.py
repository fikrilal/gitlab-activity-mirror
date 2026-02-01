from __future__ import annotations

import glob
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from gitlab_sync.storage.log_store import sanitize_markdown_table_cell


@dataclass(frozen=True)
class LogCleanupPaths:
    main_log: Path = Path("gitlab_mirror_log.md")
    archive_glob: str = "logs/gitlab_mirror_log_*.md"


def _parse_row(row: str) -> list[str]:
    row = row.strip()
    if not row.startswith("|"):
        return []
    return [cell.strip() for cell in row.strip("|").split("|")]


def _ensure_separator(lines: list[str], *, header_index: int) -> None:
    if header_index + 1 < len(lines) and lines[header_index + 1].startswith("|----"):
        return
    lines.insert(header_index + 1, "|------|------|---------------|-----------|------------------|")


def cleanup_log_file(path: Path) -> None:
    lines = path.read_text(encoding="utf-8").splitlines()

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

    if header_index == -1 or not header_has_commit_id:
        # Nothing to cleanup for old formats.
        return

    _ensure_separator(lines, header_index=header_index)

    entries_by_key: dict[str, dict] = {}
    for raw in lines[header_index + 2 :]:
        if not raw.startswith("|"):
            continue
        cells = _parse_row(raw)
        if len(cells) < 5:
            continue

        date_str = cells[0]
        time_str = cells[1]
        origin = cells[-1]
        commit_id = cells[-2]
        message = " | ".join(cells[2:-2]).strip() if len(cells) > 5 else cells[2].strip()

        if not date_str or not time_str:
            continue

        # Keep messages table-safe.
        message = sanitize_markdown_table_cell(message)

        key = commit_id if commit_id and commit_id != "N/A" else f"{date_str}:{time_str}:{message}"
        entries_by_key[key] = {
            "date": date_str,
            "time": time_str,
            "message": message,
            "commit_id": commit_id,
            "origin": origin,
        }

    def sort_key(entry: dict) -> datetime:
        return datetime.strptime(f"{entry['date']} {entry['time']}", "%Y-%m-%d %H:%M:%S")

    entries = sorted(entries_by_key.values(), key=sort_key, reverse=True)

    pre = lines[: header_index + 2]
    rows = [
        f"| {e['date']} | {e['time']} | {e['message']} | {e['commit_id']} | {e['origin']} |"
        for e in entries
    ]

    path.write_text("\n".join(pre + rows) + "\n", encoding="utf-8")


def cleanup_logs(*, paths: LogCleanupPaths | None = None) -> None:
    paths = paths or LogCleanupPaths()

    if paths.main_log.exists():
        cleanup_log_file(paths.main_log)

    for archive in sorted(glob.glob(paths.archive_glob)):
        archive_path = Path(archive)
        if archive_path.exists():
            cleanup_log_file(archive_path)
