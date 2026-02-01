from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from gitlab_sync.storage.state_store import StateStore, StateStorePaths


def test_state_store_reads_jsonl(tmp_path: Path) -> None:
    state = tmp_path / "mirrored.jsonl"
    state.write_text(
        "\n".join(
            [
                json.dumps({"sha": "a" * 40}),
                json.dumps({"commit_id": "b" * 40}),
                "not-json",
                "",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    store = StateStore(paths=StateStorePaths(state_file=state, main_log=tmp_path / "missing.md"))
    shas = store.load_mirrored_shas()
    assert "a" * 40 in shas
    assert "b" * 40 in shas


def test_state_store_parses_log_commit_ids(tmp_path: Path) -> None:
    log = tmp_path / "gitlab_mirror_log.md"
    log.write_text(
        "\n".join(
            [
                "# Log",
                "",
                "| Date | Time | Commit Message | Commit ID | Original/Mirror |",
                "|------|------|---------------|-----------|------------------|",
                f"| 2026-01-01 | 10:00:00 | msg | {'c' * 40} | Original |",
                "| 2026-01-01 | 10:00:01 | msg | N/A | Original |",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    store = StateStore(paths=StateStorePaths(state_file=tmp_path / "missing.jsonl", main_log=log))
    shas = store.load_mirrored_shas()
    assert "c" * 40 in shas


def test_state_store_reads_git_history_markers(tmp_path: Path, monkeypatch) -> None:
    def fake_run(*args, **kwargs):
        return SimpleNamespace(
            stdout=f"GitLab-Commit: {'d' * 40}\nOther: ignored\nGitLab-Commit: {'e' * 40}\n",
            returncode=0,
        )

    monkeypatch.setattr("gitlab_sync.storage.state_store.subprocess.run", fake_run)
    store = StateStore(
        paths=StateStorePaths(
            state_file=tmp_path / "missing.jsonl", main_log=tmp_path / "missing.md"
        )
    )
    shas = store.load_mirrored_shas()
    assert "d" * 40 in shas
    assert "e" * 40 in shas
