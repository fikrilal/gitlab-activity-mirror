from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from gitlab_sync.app.activity_service import GitLabActivityService
from gitlab_sync.config import Settings


@dataclass
class FakeGitLabClient:
    commits: list[dict[str, Any]]

    def get_current_user(self) -> dict[str, Any] | None:
        return None

    def get_user_by_username(self, username: str) -> dict[str, Any] | None:
        return {"id": 1}

    def get_user(self, user_id: int) -> dict[str, Any] | None:
        return {"name": "Test User"}

    def list_groups(self, *, min_access_level: int = 10) -> list[dict[str, Any]]:
        return []

    def list_group_projects(self, group_id: int) -> list[dict[str, Any]]:
        return []

    def list_projects(self, *, membership: bool = True) -> list[dict[str, Any]]:
        return [
            {
                "id": 123,
                "name": "proj",
                "path_with_namespace": "ns/proj",
            }
        ]

    def list_project_commits(
        self,
        project_id: int,
        *,
        since: str,
        until: str,
        author: str | None = None,
    ) -> list[dict[str, Any]]:
        return list(self.commits)


def test_activity_service_filters_commits_outside_work_hours() -> None:
    settings = Settings(
        gitlab_username="user",
        gitlab_token="token",
        gitlab_author_query=None,
        debug_mode=False,
        exact_messages=True,
        work_hours_only=True,
        work_hours_start=7,
        work_hours_end=21,
    )

    inside = {
        "id": "a" * 40,
        "committed_date": "2026-01-02T10:00:00Z",  # 17:00 Jakarta
        "title": "Inside hours",
    }
    outside = {
        "id": "b" * 40,
        "committed_date": "2026-01-02T15:00:00Z",  # 22:00 Jakarta
        "title": "Outside hours",
    }

    service = GitLabActivityService(settings, client=FakeGitLabClient(commits=[inside, outside]))
    commits = service.get_commit_dicts_for_dates(["2026-01-02"])

    assert [c["commit_id"] for c in commits] == ["a" * 40]
