from __future__ import annotations

from datetime import datetime, timezone

from gitlab_sync.domain.policies import is_within_work_hours, jakarta_date


def test_jakarta_date_converts_from_utc() -> None:
    dt = datetime(2026, 1, 1, 0, 0, 0, tzinfo=timezone.utc)  # 07:00 Jakarta
    assert jakarta_date(dt) == "2026-01-01"


def test_is_within_work_hours_bounds() -> None:
    start, end = 7, 21

    at_start = datetime(2026, 1, 1, 0, 0, 0, tzinfo=timezone.utc)  # 07:00 Jakarta
    assert is_within_work_hours(at_start, work_hours_start=start, work_hours_end=end)

    at_end = datetime(2026, 1, 1, 14, 0, 0, tzinfo=timezone.utc)  # 21:00 Jakarta
    assert not is_within_work_hours(at_end, work_hours_start=start, work_hours_end=end)
