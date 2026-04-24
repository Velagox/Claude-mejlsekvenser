from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from mailseq.scheduler.pacing import PacingPolicy


def test_schedule_respects_min_max_interval():
    policy = PacingPolicy(min_seconds=30, max_seconds=60, business_hours=False)
    start = datetime(2026, 4, 24, 10, 0, tzinfo=timezone.utc)
    times = policy.schedule(10, start=start)
    assert len(times) == 10
    assert times[0] == start
    for prev, nxt in zip(times, times[1:]):
        gap = (nxt - prev).total_seconds()
        assert 30 <= gap <= 60


def test_schedule_clamps_to_business_hours_start():
    policy = PacingPolicy(
        min_seconds=60, max_seconds=60, business_hours=True, start_hour=9, end_hour=17
    )
    before_hours = datetime(2026, 4, 24, 6, 0).astimezone()
    times = policy.schedule(3, start=before_hours)
    first_local = times[0].astimezone()
    assert first_local.hour == 9
    assert first_local.minute == 0


def test_schedule_skips_to_next_day_when_after_hours():
    policy = PacingPolicy(
        min_seconds=60, max_seconds=60, business_hours=True, start_hour=9, end_hour=17
    )
    late = datetime(2026, 4, 24, 19, 0).astimezone()
    times = policy.schedule(1, start=late)
    first_local = times[0].astimezone()
    assert first_local.date() == late.date() + timedelta(days=1)
    assert first_local.hour == 9


def test_schedule_rolls_into_next_day_mid_batch():
    policy = PacingPolicy(
        min_seconds=300, max_seconds=300, business_hours=True, start_hour=9, end_hour=10
    )
    start = datetime(2026, 4, 24, 9, 0).astimezone()
    times = policy.schedule(20, start=start)
    dates = {t.astimezone().date() for t in times}
    assert len(dates) >= 2


@pytest.mark.parametrize("count", [1, 50, 300])
def test_schedule_produces_monotonic_output(count: int):
    policy = PacingPolicy(min_seconds=1, max_seconds=5, business_hours=False)
    start = datetime(2026, 4, 24, 9, 0, tzinfo=timezone.utc)
    times = policy.schedule(count, start=start)
    for prev, nxt in zip(times, times[1:]):
        assert nxt >= prev
