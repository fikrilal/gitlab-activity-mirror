from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from gitlab_sync.adapters.git_repo import GitCommitDates, GitRepo
from gitlab_sync.storage.state_store import StateStore

from gitlab_sync.storage.log_store import update_activity_log

logger = logging.getLogger(__name__)


def _build_commit_subject(commit: dict[str, Any], *, exact_messages: bool) -> str:
    message = (commit.get("message") or "").strip()
    commit_id = (commit.get("commit_id") or "").strip()

    if exact_messages and message:
        return message

    short = commit_id[:8] if commit_id else "unknown"
    return f"Mirror GitLab commit {short}"


def _build_commit_body(commit: dict[str, Any]) -> str:
    commit_id = (commit.get("commit_id") or "").strip()
    project = (commit.get("project_path") or commit.get("project") or "").strip()
    url = (commit.get("web_url") or "").strip()

    lines: list[str] = []
    if commit_id:
        lines.append(f"GitLab-Commit: {commit_id}")
    if project:
        lines.append(f"GitLab-Project: {project}")
    if url:
        lines.append(f"GitLab-URL: {url}")
    lines.append(f"Mirrored-At: {datetime.now(timezone.utc).isoformat()}")
    return "\n".join(lines)


def mirror_commits(
    commits: list[dict[str, Any]],
    *,
    exact_messages: bool,
    state_store: StateStore | None = None,
    git_repo: GitRepo | None = None,
) -> int:
    if not commits:
        logger.info("No commits to mirror")
        return 0

    state_store = state_store or StateStore()
    git_repo = git_repo or GitRepo()

    mirrored = state_store.load_mirrored_shas()
    logger.info("Loaded %s mirrored GitLab SHAs", len(mirrored))

    new_commits: list[dict[str, Any]] = []
    for commit in commits:
        commit_id = commit.get("commit_id")
        if not commit_id:
            continue
        if commit_id in mirrored:
            continue
        new_commits.append(commit)

    if not new_commits:
        logger.info("No new GitLab commits to mirror")
        return 0

    logger.info("Creating %s mirror commit(s)", len(new_commits))

    state_file_before = state_store.state_file_path()

    for i, commit in enumerate(new_commits, start=1):
        commit_id = commit.get("commit_id")
        timestamp = commit.get("timestamp")

        logger.info("Creating mirror commit %s/%s (%s)", i, len(new_commits), commit_id)

        # Update log first, so the mirror commit also records it.
        updated_log_file = update_activity_log(commit, "gitlab_mirror_log.md")

        # Record state (so future runs are idempotent).
        state_store.record_mirrored_sha(commit_id, source="mirror")

        subject = _build_commit_subject(commit, exact_messages=exact_messages)
        body = _build_commit_body(commit)

        files_to_add = [updated_log_file, str(state_store.state_file_path())]
        git_repo.add(files_to_add)

        dates = None
        if timestamp:
            dates = GitCommitDates(author_date=timestamp, committer_date=timestamp)

        git_repo.commit(subject=subject, body=body, dates=dates)

        mirrored.add(commit_id)

    # Push once for the whole batch.
    git_repo.push()

    state_file_after = state_store.state_file_path()
    if state_file_before != state_file_after:
        logger.info("State file path changed from %s to %s", state_file_before, state_file_after)

    return 0
