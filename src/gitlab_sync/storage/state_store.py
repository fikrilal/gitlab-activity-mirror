from __future__ import annotations

import glob
import json
import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class StateStorePaths:
    state_file: Path = Path("state/mirrored_commits.jsonl")
    main_log: Path = Path("gitlab_mirror_log.md")
    archive_glob: str = "logs/gitlab_mirror_log_*.md"


class StateStore:
    def __init__(self, *, paths: StateStorePaths | None = None) -> None:
        self._paths = paths or StateStorePaths()

    def state_file_path(self) -> Path:
        return self._paths.state_file

    def load_mirrored_shas(self) -> set[str]:
        shas: set[str] = set()
        shas.update(self._load_from_jsonl())
        shas.update(self._load_from_git_history())

        # Migration fallback: existing installations tracked GitLab SHAs only in markdown logs.
        # Keep this until we are confident the state file + commit metadata cover all history.
        shas.update(self._load_from_logs())
        return shas

    def record_mirrored_sha(self, sha: str, *, source: str = "mirror") -> None:
        sha = sha.strip()
        if not sha:
            return

        self._paths.state_file.parent.mkdir(parents=True, exist_ok=True)
        record = {"sha": sha, "source": source}
        with self._paths.state_file.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, sort_keys=True) + "\n")

    def _load_from_jsonl(self) -> set[str]:
        path = self._paths.state_file
        if not path.exists():
            return set()

        shas: set[str] = set()
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(obj, dict):
                value = obj.get("sha") or obj.get("commit_id")
                if isinstance(value, str) and value.strip():
                    shas.add(value.strip())
        return shas

    def _load_from_git_history(self) -> set[str]:
        try:
            result = subprocess.run(
                ["git", "log", "--format=%B", "--grep=^GitLab-Commit:"],
                check=False,
                capture_output=True,
                text=True,
            )
        except Exception:
            return set()

        shas: set[str] = set()
        for line in result.stdout.splitlines():
            if not line.startswith("GitLab-Commit:"):
                continue
            value = line.split(":", 1)[1].strip()
            if value:
                shas.add(value)
        return shas

    def _load_from_logs(self) -> set[str]:
        files: list[Path] = []
        if self._paths.main_log.exists():
            files.append(self._paths.main_log)
        files.extend(Path(p) for p in sorted(glob.glob(self._paths.archive_glob)))

        shas: set[str] = set()
        for path in files:
            shas.update(self._load_from_single_log(path))
        return shas

    @staticmethod
    def _load_from_single_log(path: Path) -> set[str]:
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except Exception:
            return set()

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
            return set()

        def parse_row(row: str) -> list[str]:
            row = row.strip()
            if not row.startswith("|"):
                return []
            return [cell.strip() for cell in row.strip("|").split("|")]

        shas: set[str] = set()
        for row in lines[header_index + 2 :]:
            cells = parse_row(row)
            if len(cells) < 4:
                continue
            commit_id = cells[-2].strip()
            if not commit_id or commit_id in {"N/A", "Manual"}:
                continue
            shas.add(commit_id)
        return shas
