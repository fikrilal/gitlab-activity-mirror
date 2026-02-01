from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from typing import Iterable


@dataclass(frozen=True)
class GitCommitDates:
    author_date: str
    committer_date: str


class GitRepo:
    def __init__(self, *, cwd: str | None = None) -> None:
        self._cwd = cwd

    def add(self, paths: Iterable[str]) -> None:
        paths_list = list(paths)
        if not paths_list:
            return
        subprocess.run(["git", "add", *paths_list], check=True, cwd=self._cwd)

    def commit(
        self, *, subject: str, body: str | None = None, dates: GitCommitDates | None = None
    ) -> None:
        env = os.environ.copy()
        if dates:
            env["GIT_AUTHOR_DATE"] = dates.author_date
            env["GIT_COMMITTER_DATE"] = dates.committer_date

        cmd = ["git", "commit", "-m", subject]
        if body:
            cmd += ["-m", body]

        subprocess.run(cmd, check=True, cwd=self._cwd, env=env)

    def push(self) -> None:
        subprocess.run(["git", "push", "origin", "HEAD"], check=True, cwd=self._cwd)
