"""Unit tests for pure dashboard period, trend and bucketing rules."""

from datetime import datetime, timedelta, timezone

import pytest

from app.core.dashboard_rules import (
    BUCKET_SPECS,
    PERIOD_DAYS,
    QUALITY_BUCKET_LABELS,
    bucket_windows,
    completion_rate,
    quality_bucket_index,
    trend_for,
    window_bounds,
)

NOW = datetime(2026, 12, 31, 12, 0, tzinfo=timezone.utc)


@pytest.mark.parametrize("period", ["7d", "30d", "90d"])
def test_window_bounds_equal_length_and_non_overlapping(period):
    current_start, current_end, previous_start, previous_end = window_bounds(NOW, period)
    days = PERIOD_DAYS[period]
    assert current_end == NOW
    assert current_start == NOW - timedelta(days=days)
    assert previous_start == NOW - timedelta(days=2 * days)
    assert previous_end == current_start
    assert current_end - current_start == timedelta(days=days)
    assert previous_end - previous_start == timedelta(days=days)
    assert previous_end <= current_start


@pytest.mark.parametrize("period", ["7d", "30d", "90d"])
def test_bucket_windows_cover_current_window(period):
    buckets = bucket_windows(NOW, period)
    count, step_days = BUCKET_SPECS[period]
    assert len(buckets) == count
    assert buckets[0][0] == NOW - timedelta(days=PERIOD_DAYS[period])
    assert buckets[-1][1] == NOW
    for idx, (start, end) in enumerate(buckets):
        assert end - start == timedelta(days=step_days)
        if idx:
            assert buckets[idx - 1][1] == start


@pytest.mark.parametrize(
    ("score", "expected_label"),
    [
        (100, "90-100"),
        (90, "90-100"),
        (89.99, "80-89"),
        (80, "80-89"),
        (79.99, "70-79"),
        (70, "70-79"),
        (69.99, "50-69"),
        (50, "50-69"),
        (49.99, "below-50"),
        (0, "below-50"),
    ],
)
def test_quality_bucket_boundaries(score, expected_label):
    assert QUALITY_BUCKET_LABELS[quality_bucket_index(score)] == expected_label


@pytest.mark.parametrize(
    ("previous", "current", "expected"),
    [
        (None, 80.0, "stable"),
        (80.0, None, "stable"),
        (80.0, 80.9, "stable"),
        (80.0, 79.1, "stable"),
        (80.0, 81.0, "improving"),
        (80.0, 79.0, "declining"),
    ],
)
def test_trend_for(previous, current, expected):
    assert trend_for(previous, current) == expected


def test_completion_rate():
    assert completion_rate(0, 0) == 0.0
    assert completion_rate(1, 3) == 33.3
    assert completion_rate(3, 3) == 100.0
