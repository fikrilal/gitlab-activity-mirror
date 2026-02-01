from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest

from gitlab_sync.storage.log_store import sanitize_markdown_table_cell, update_activity_log


def test_sanitize_markdown_table_cell_escapes_pipes_and_newlines() -> None:
    assert sanitize_markdown_table_cell("a|b") == "a&#124;b"
    assert sanitize_markdown_table_cell("a\r\nb") == "a b"


def test_update_activity_log_writes_archive_for_past_month(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    commit = {
        "timestamp": "2000-01-15T12:00:00+00:00",
        "message": "msg",
        "commit_id": "a" * 40,
    }

    updated = update_activity_log(commit, "gitlab_mirror_log.md")
    assert updated == str(Path("logs") / "gitlab_mirror_log_2000_01.md")

    content = Path(updated).read_text(encoding="utf-8")
    assert "| 2000-01-15 | 12:00:00 | msg |" in content


def test_update_activity_log_writes_main_log_for_current_month(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    now = datetime.now(timezone.utc).isoformat()
    commit = {"timestamp": now, "message": "msg", "commit_id": "b" * 40}

    updated = update_activity_log(commit, "gitlab_mirror_log.md")
    assert updated == "gitlab_mirror_log.md"

    content = Path(updated).read_text(encoding="utf-8")
    assert "GitLab Activity Mirror Log" in content
