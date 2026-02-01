from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

import requests

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class GitLabClientConfig:
    base_url: str = "https://gitlab.com/api/v4"
    per_page: int = 100
    timeout_seconds: int = 30
    max_pages: int = 50


class GitLabClient:
    def __init__(self, token: str, *, config: GitLabClientConfig | None = None) -> None:
        self._config = config or GitLabClientConfig()
        self._session = requests.Session()
        self._session.headers.update({"PRIVATE-TOKEN": token})

    def _request(self, path: str, *, params: dict[str, Any]) -> requests.Response:
        url = f"{self._config.base_url}{path}"
        return self._session.get(url, params=params, timeout=self._config.timeout_seconds)

    def get_paginated(self, path: str, *, params: dict[str, Any]) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []

        page = 1
        while page <= self._config.max_pages:
            current_page = page
            params_with_page = dict(params)
            params_with_page.setdefault("per_page", self._config.per_page)
            params_with_page["page"] = current_page

            response = self._request(path, params=params_with_page)

            if response.status_code != 200:
                logger.error(
                    "GitLab API error %s for %s: %s", response.status_code, path, response.text
                )
                return items

            batch = response.json()
            if not isinstance(batch, list):
                logger.warning(
                    "Unexpected GitLab API response type for %s: %s", path, type(batch).__name__
                )
                return items

            if not batch:
                return items

            items.extend(batch)

            next_page = response.headers.get("X-Next-Page")
            if not next_page or next_page == "0":
                return items

            try:
                next_page_int = int(next_page)
            except ValueError:
                return items

            if next_page_int <= current_page:
                return items

            page = next_page_int

        logger.warning("Reached max pages (%s) for %s", self._config.max_pages, path)
        return items

    def get_user_by_username(self, username: str) -> dict[str, Any] | None:
        users = self.get_paginated("/users", params={"username": username})
        if not users:
            return None
        return users[0]

    def get_current_user(self) -> dict[str, Any] | None:
        response = self._request("/user", params={})
        if response.status_code != 200:
            return None
        data = response.json()
        if not isinstance(data, dict):
            return None
        return data

    def get_user(self, user_id: int) -> dict[str, Any] | None:
        response = self._request(f"/users/{user_id}", params={})
        if response.status_code != 200:
            return None
        data = response.json()
        if not isinstance(data, dict):
            return None
        return data

    def get_project(self, project_id: int) -> dict[str, Any] | None:
        response = self._request(f"/projects/{project_id}", params={})
        if response.status_code != 200:
            return None
        data = response.json()
        if not isinstance(data, dict):
            return None
        return data

    def get_user_events(self, user_id: int, *, date: str) -> list[dict[str, Any]]:
        return self.get_paginated(
            f"/users/{user_id}/events",
            params={"after": date, "before": date, "per_page": self._config.per_page},
        )

    def list_groups(self, *, min_access_level: int = 10) -> list[dict[str, Any]]:
        return self.get_paginated("/groups", params={"min_access_level": min_access_level})

    def list_group_projects(self, group_id: int) -> list[dict[str, Any]]:
        return self.get_paginated(f"/groups/{group_id}/projects", params={})

    def list_user_projects(self, user_id: int, *, membership: bool = True) -> list[dict[str, Any]]:
        params: dict[str, Any] = {}
        if membership:
            params["membership"] = "true"
        return self.get_paginated(f"/users/{user_id}/projects", params=params)

    def list_projects(self, *, membership: bool = True) -> list[dict[str, Any]]:
        params: dict[str, Any] = {"simple": "true"}
        if membership:
            params["membership"] = "true"
        return self.get_paginated("/projects", params=params)

    def list_project_commits(
        self,
        project_id: int,
        *,
        since: str,
        until: str,
        author: str | None = None,
    ) -> list[dict[str, Any]]:
        # IMPORTANT: We want to mirror contributions, not just default-branch history.
        # GitLab defaults to the project's default branch unless `all=true` is specified.
        params: dict[str, Any] = {"since": since, "until": until, "all": "true"}
        if author:
            params["author"] = author
        return self.get_paginated(f"/projects/{project_id}/repository/commits", params=params)
