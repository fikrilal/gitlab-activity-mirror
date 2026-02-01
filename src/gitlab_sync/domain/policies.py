from __future__ import annotations

from datetime import datetime, timedelta, timezone


JAKARTA_TZ = timezone(timedelta(hours=7))


def jakarta_date(dt: datetime) -> str:
    return dt.astimezone(JAKARTA_TZ).strftime("%Y-%m-%d")


def is_within_work_hours(
    dt: datetime,
    *,
    work_hours_start: int,
    work_hours_end: int,
) -> bool:
    local = dt.astimezone(JAKARTA_TZ)
    return work_hours_start <= local.hour < work_hours_end
