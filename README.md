# GitLab Synchronizer

A system that automatically mirrors your GitLab contributions to GitHub, ensuring your GitHub activity graph reflects all your work.

## Overview

This repo mirrors GitLab commits into a GitHub repository by creating **one mirror commit per GitLab commit** (it does **not** sync code).

High-level flow:
1. GitHub Actions runs `python -m gitlab_sync mirror` daily (or you run it manually).
2. The tool lists your GitLab projects and fetches repository commits for the target date(s).
3. Commits are filtered by Jakarta date and (optionally) Jakarta work-hours.
4. Each eligible GitLab commit SHA becomes a single “mirror commit” in this repo, with matching timestamps.
5. The system persists state so reruns/backfills are safe.

## Features

- **Idempotent mirroring**: Dedup is based on stable GitLab commit SHA (no “date:message” guessing)
- **Work-hours filtering**: Filters based on commit timestamps in Jakarta time (not the runner time)
- **Monthly Log Archiving**: Automatically organizes logs by month to keep the main log file manageable
- **Log Cleanup Utility**: Removes duplicates and ensures consistent formatting across all log files
- **Git history metadata**: Mirror commits include `GitLab-Commit: <sha>` + project metadata

## Quick start (GitHub Actions)

### 1) Required secrets
Add these repository secrets:
- `GITLAB_TOKEN`: GitLab Personal Access Token (needs access to the repos you want to scan)

This repo uses the built-in GitHub Actions `GITHUB_TOKEN` to push mirror commits back to the repo
(workflows request `contents: write`).

### 2) Recommended repository variables
Add these repository variables (Settings → Secrets and variables → Actions → Variables):
- `GITLAB_USERNAME`: your GitLab username

Optional (recommended if “0 commits found” happens):
- `GITLAB_AUTHOR_QUERY`: best value is your git author email (e.g. `your.name@company.com`)

### 3) Run it
- Daily mirror workflow: `.github/workflows/mirror-gitlab.yml`
- Backfill workflows:
  - `.github/workflows/single_day_backfill.yml`
  - `.github/workflows/backfill.yml`
  - `.github/workflows/date_list_backfill.yml`

## Configuration reference

Environment variables:

| Variable | Default | Purpose |
|---|---:|---|
| `GITLAB_TOKEN` | (required) | GitLab token used for API calls |
| `GITLAB_USERNAME` | (required) | GitLab username to mirror |
| `GITLAB_AUTHOR_QUERY` | auto | Author filter; set to your git author email for best results |
| `WORK_HOURS_ONLY` | `true` | If `true`, only mirror commits made during work hours (Jakarta time) |
| `WORK_HOURS_START` | `7` | Start hour (Jakarta time, 0–23) |
| `WORK_HOURS_END` | `21` | End hour (Jakarta time, 0–23, end is exclusive) |
| `EXACT_MESSAGES` | `true` | If `true`, mirror commit subject uses GitLab commit title |
| `DEBUG_MODE` | `false` | Enables debug logging + request logging |

## Usage

### Backfill (missed days)

If the system didn’t run on a day (e.g. `2026-01-31`), backfill it:
- GitHub Actions: run `.github/workflows/single_day_backfill.yml` with `date=2026-01-31`
- Local CLI:
  ```bash
  python -m gitlab_sync backfill --start-date 2026-01-31 --end-date 2026-01-31
  ```

Reruns are safe: dedup is SHA-based.

### Automatic syncing

The system runs automatically at 8 PM Jakarta time (1 PM UTC) every day. It will:
- Mirror any new commits found to GitHub
- Update the log file with details of all mirrored commits

### Manual syncing

You can manually trigger the workflow from the GitHub Actions tab.

### Local CLI

This repo uses a `src/` layout, so `python -m gitlab_sync ...` requires the package to be installed.

**macOS/Linux (bash):**

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -U pip
python -m pip install -e ".[dev]"

export GITLAB_TOKEN="..."
export GITLAB_USERNAME="your-gitlab-username"
export GITLAB_AUTHOR_QUERY="your.name@company.com"  # recommended

python -m gitlab_sync mirror
```

**Windows (PowerShell):**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -U pip
python -m pip install -e ".[dev]"

$env:GITLAB_TOKEN="..."
$env:GITLAB_USERNAME="your-gitlab-username"
$env:GITLAB_AUTHOR_QUERY="your.name@company.com"  # recommended

python -m gitlab_sync mirror
```

Other commands:

```bash
python -m gitlab_sync backfill --start-date 2026-01-01 --end-date 2026-01-31
python -m gitlab_sync cleanup
python -m gitlab_sync report
python -m gitlab_sync verify
```

If you see `No module named gitlab_sync`, the package isn’t installed in that Python environment.

### Outputs (what changes in the repo)

- Current month log: `gitlab_mirror_log.md`
- Archived month logs: `logs/gitlab_mirror_log_YYYY_MM.md`
- State store (append-only): `state/mirrored_commits.jsonl`
- Reports: `reports/activity_report.json`, `reports/activity_summary.md`

Mirror commits include a body marker like `GitLab-Commit: <sha>` for auditability and idempotency.

### Log management

The system includes several utilities for log management:

- **Monthly Archiving**: Older logs are automatically moved to dated archive files in the `logs/` directory
- **Log Cleanup**: Run `python -m gitlab_sync cleanup` to:
  - Remove duplicate entries
  - Fix formatting issues
  - Sort entries by date (newest first)
  - Ensure proper markdown table formatting

## Architecture

The main implementation lives in `src/gitlab_sync/` and is run via `python -m gitlab_sync ...`.

Key components:
- `gitlab_sync.adapters.gitlab_client.GitLabClient`: GitLab API + pagination
- `gitlab_sync.app.activity_service.GitLabActivityService`: project discovery + commit filtering
- `gitlab_sync.app.mirror_committer`: idempotent mirroring and git commit creation
- `gitlab_sync.storage.state_store.StateStore`: mirrored SHA store (JSONL + git history markers)
- `gitlab_sync.storage.log_store`: Markdown log writing + monthly archives

## Troubleshooting

- **No commits being mirrored**: Check if your GitLab token has expired
- **0 commits found but you’re sure you committed**:
  - Set `GITLAB_AUTHOR_QUERY` to your git author email (recommended).
  - For backfills, consider `WORK_HOURS_ONLY=false` if you committed outside work hours.
  - Run with `DEBUG_MODE=true` and inspect the GitLab API calls.
- **No module named `gitlab_sync`**: Install the package with `python -m pip install -e ".[dev]"`
- **Duplicate commits**: The mirror is SHA-idempotent; run `python -m gitlab_sync cleanup` only to clean logs
- **Formatting issues in logs**: Run `python -m gitlab_sync cleanup`
- **API rate limiting**: Reduce project scope or backfill in smaller ranges
