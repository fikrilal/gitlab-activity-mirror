from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    gitlab_username: str
    gitlab_token: str
    gitlab_author_query: str | None
    debug_mode: bool
    exact_messages: bool
    work_hours_only: bool
    work_hours_start: int
    work_hours_end: int


def _get_bool_env(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "y", "on"}


def load_settings() -> Settings:
    gitlab_username = os.environ.get("GITLAB_USERNAME")
    gitlab_token = os.environ.get("GITLAB_TOKEN")

    if not gitlab_username:
        raise ValueError("GITLAB_USERNAME must be set")
    if not gitlab_token:
        raise ValueError("GITLAB_TOKEN must be set")

    work_hours_only = _get_bool_env("WORK_HOURS_ONLY", True)
    work_hours_start = int(os.environ.get("WORK_HOURS_START", "7"))
    work_hours_end = int(os.environ.get("WORK_HOURS_END", "21"))

    return Settings(
        gitlab_username=gitlab_username,
        gitlab_token=gitlab_token,
        gitlab_author_query=os.environ.get("GITLAB_AUTHOR_QUERY") or None,
        debug_mode=_get_bool_env("DEBUG_MODE", False),
        exact_messages=_get_bool_env("EXACT_MESSAGES", True),
        work_hours_only=work_hours_only,
        work_hours_start=work_hours_start,
        work_hours_end=work_hours_end,
    )
