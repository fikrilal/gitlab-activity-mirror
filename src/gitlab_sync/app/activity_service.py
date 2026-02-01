from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from gitlab_sync.adapters.gitlab_client import GitLabClient
from gitlab_sync.config import Settings
from gitlab_sync.domain.policies import jakarta_date, is_within_work_hours

logger = logging.getLogger(__name__)


def _parse_timestamp(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None

    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


@dataclass(frozen=True)
class ProjectRef:
    id: int
    name: str
    path: str


class GitLabActivityService:
    def __init__(self, settings: Settings, *, client: GitLabClient | None = None) -> None:
        self._settings = settings
        self._client = client or GitLabClient(settings.gitlab_token)

        current_user = self._client.get_current_user() or {}
        if (
            current_user.get("username") == settings.gitlab_username
            and current_user.get("id") is not None
        ):
            profile = current_user
            self._user_id = int(current_user["id"])
        else:
            user = self._client.get_user_by_username(settings.gitlab_username)
            if not user or "id" not in user:
                raise ValueError(
                    f"Unable to resolve GitLab user for username '{settings.gitlab_username}'"
                )
            self._user_id = int(user["id"])
            profile = self._client.get_user(self._user_id) or {}

        self._author_tokens = self._build_author_tokens(profile, settings=settings)
        self._author_query = self._pick_author_query(profile, settings=settings)
        logger.debug(
            "Using author query for API requests: %s", self._mask_author(self._author_query)
        )

        self._projects = self._load_projects()

    @staticmethod
    def _mask_author(value: str | None) -> str:
        if not value:
            return "<none>"
        if "@" in value:
            local, _, domain = value.partition("@")
            if len(local) <= 2:
                return f"**@{domain}"
            return f"{local[:2]}***@{domain}"
        if len(value) <= 4:
            return "***"
        return f"{value[:2]}***{value[-2:]}"

    @staticmethod
    def _build_author_tokens(profile: dict[str, Any], *, settings: Settings) -> dict[str, set[str]]:
        raw: list[str] = []
        for item in (
            settings.gitlab_author_query,
            profile.get("commit_email"),
            profile.get("public_email"),
            profile.get("email"),
            profile.get("name"),
            profile.get("username"),
            settings.gitlab_username,
        ):
            if not item:
                continue
            if isinstance(item, str) and item.strip():
                raw.append(item.strip())

        emails: set[str] = set()
        strings: set[str] = set()
        for token in raw:
            t = token.lower()
            if "@" in t:
                emails.add(t)
            else:
                strings.add(t)

        return {"emails": emails, "strings": strings}

    @staticmethod
    def _pick_author_query(profile: dict[str, Any], *, settings: Settings) -> str | None:
        if settings.gitlab_author_query:
            return settings.gitlab_author_query

        for key in ("commit_email", "public_email", "email", "name", "username"):
            value = profile.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()

        return settings.gitlab_username

    def _load_projects(self) -> list[ProjectRef]:
        projects_by_id: dict[int, ProjectRef] = {}

        for group in self._client.list_groups(min_access_level=10):
            group_id = group.get("id")
            if group_id is None:
                continue
            for project in self._client.list_group_projects(int(group_id)):
                self._add_project(projects_by_id, project)

        # Prefer listing projects via /projects?membership=true, which reliably includes group projects for
        # the authenticated token user. `/users/:id/projects` is inconsistent depending on permissions
        # and may return only owned/public projects.
        for project in self._client.list_projects(membership=True):
            self._add_project(projects_by_id, project)

        projects = list(projects_by_id.values())
        logger.info("Loaded %s GitLab project(s) to scan", len(projects))
        return projects

    @staticmethod
    def _add_project(projects_by_id: dict[int, ProjectRef], project: dict[str, Any]) -> None:
        project_id = project.get("id")
        if project_id is None:
            return

        project_id_int = int(project_id)
        name = str(project.get("name") or project.get("path") or "unknown")
        path = str(project.get("path_with_namespace") or project.get("name_with_namespace") or name)
        projects_by_id[project_id_int] = ProjectRef(id=project_id_int, name=name, path=path)

    def get_commit_dicts_for_dates(self, check_dates: list[str]) -> list[dict[str, Any]]:
        # Existing behavior checks date and previous day in UTC to cover timezone differences.
        unique: dict[str, dict[str, Any]] = {}

        projects = self._projects
        if not projects:
            projects = self._discover_projects_from_events(check_dates)
            if projects:
                logger.info("Discovered %s GitLab project(s) via events fallback", len(projects))

        for date_str in check_dates:
            base_date = datetime.strptime(date_str, "%Y-%m-%d").date()
            prev_date = (base_date - timedelta(days=1)).strftime("%Y-%m-%d")

            for project in projects:
                for check_date in (date_str, prev_date):
                    since = f"{check_date}T00:00:00Z"
                    until = f"{check_date}T23:59:59Z"

                    commits = self._client.list_project_commits(
                        project.id, since=since, until=until, author=self._author_query
                    )
                    if not commits and self._author_query:
                        # GitLab's `author=` search sometimes doesn't match the actual git author identity,
                        # especially when users commit with a different email/name. Fall back to fetching all
                        # commits for the day and filter locally using known identity tokens.
                        unfiltered = self._client.list_project_commits(
                            project.id, since=since, until=until, author=None
                        )
                        commits = [c for c in unfiltered if self._matches_author(c)]
                        if unfiltered and not commits:
                            logger.debug(
                                "No commits matched author tokens in project %s for %s; "
                                "consider setting GITLAB_AUTHOR_QUERY (e.g. to your git author email).",
                                project.id,
                                check_date,
                            )

                    for c in commits:
                        sha = (c.get("id") or c.get("sha") or "").strip()
                        if not sha:
                            continue

                        ts = (
                            c.get("committed_date") or c.get("created_at") or c.get("authored_date")
                        )
                        dt = _parse_timestamp(ts)
                        if not dt:
                            continue

                        if jakarta_date(dt) not in check_dates:
                            continue

                        if self._settings.work_hours_only and not is_within_work_hours(
                            dt,
                            work_hours_start=self._settings.work_hours_start,
                            work_hours_end=self._settings.work_hours_end,
                        ):
                            continue

                        title = (
                            (c.get("title") or c.get("message") or "GitLab commit")
                            .splitlines()[0]
                            .strip()
                        )

                        unique[sha] = {
                            "date": jakarta_date(dt),
                            "timestamp": dt.isoformat(),
                            "message": title,
                            "commit_id": sha,
                            "project": project.name,
                            "project_id": project.id,
                            "project_path": project.path,
                            "web_url": c.get("web_url"),
                        }

        commits = list(unique.values())
        commits.sort(key=lambda x: x["timestamp"])
        return commits

    def _matches_author(self, commit: dict[str, Any]) -> bool:
        emails = self._author_tokens["emails"]
        strings = self._author_tokens["strings"]

        author_email = str(commit.get("author_email") or "").strip().lower()
        committer_email = str(commit.get("committer_email") or "").strip().lower()

        if emails and (author_email in emails or committer_email in emails):
            return True

        author_name = str(commit.get("author_name") or "").strip().lower()
        committer_name = str(commit.get("committer_name") or "").strip().lower()

        for token in strings:
            if not token:
                continue
            if token in author_name or token in committer_name:
                return True
            if author_email and token in author_email:
                return True
            if committer_email and token in committer_email:
                return True

        return False

    def _discover_projects_from_events(self, check_dates: list[str]) -> list[ProjectRef]:
        project_ids: set[int] = set()
        for date_str in check_dates:
            for event in self._client.get_user_events(self._user_id, date=date_str):
                project_id = event.get("project_id")
                if project_id is None:
                    continue
                try:
                    project_ids.add(int(project_id))
                except (TypeError, ValueError):
                    continue

        if not project_ids:
            return []

        discovered: list[ProjectRef] = []
        for project_id in sorted(project_ids):
            details = self._client.get_project(project_id) or {}
            name = str(details.get("name") or f"project-{project_id}")
            path = str(
                details.get("path_with_namespace")
                or details.get("name_with_namespace")
                or details.get("path")
                or name
            )
            discovered.append(ProjectRef(id=project_id, name=name, path=path))
        return discovered
