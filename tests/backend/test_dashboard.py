"""Step 5 dashboard endpoints: auth, shapes, aggregates, periods and limits."""

from datetime import timedelta

import pytest

from app.core.time import utc_now
from app.models.system import AppSetting

DASHBOARD_PATHS = [
    "/api/v1/dashboard/summary",
    "/api/v1/dashboard/analysis-trend",
    "/api/v1/dashboard/quality-distribution",
    "/api/v1/dashboard/employee-ranking",
    "/api/v1/dashboard/recent-activity",
]
SUMMARY_FIELDS = {
    "total_calls",
    "analyzed_calls",
    "completion_rate",
    "pending_calls",
    "processing_calls",
    "avg_quality_score",
    "avg_quality_score_change",
    "low_score_calls",
    "total_calls_change",
}
QUALITY_LABELS = ["90-100", "80-89", "70-79", "50-69", "below-50"]
AGENT_FIELDS = {"id", "employee_code", "full_name"}
CALL_READ_FIELDS = {
    "id",
    "call_code",
    "agent",
    "ticket",
    "shift",
    "started_at",
    "business_date",
    "duration_seconds",
    "analysis_status",
    "slot_type",
    "total_score",
    "audio_format",
    "avg_duration_seconds",
    "duration_ratio",
    "created_at",
}


def _assert_error(res, status_code: int, code: str):
    assert res.status_code == status_code, res.text
    body = res.json()
    assert body["success"] is False
    assert body["data"] is None and body["meta"] is None
    assert body["error"]["code"] == code
    assert isinstance(body["error"]["details"], list)
    assert body["error"]["request_id"] == res.headers["X-Request-ID"]


def _data(res):
    body = res.json()
    assert body["success"] is True
    assert body["message"] == "Operation completed successfully"
    assert body["meta"] is None
    return body["data"]


def test_dashboard_auth_period_validation_and_empty_database(dashboard_env):
    client, _, supervisor, agent, seed = dashboard_env
    for path in DASHBOARD_PATHS:
        _assert_error(client.get(path), 401, "UNAUTHORIZED")
        _assert_error(client.get(path, headers=seed.headers(agent)), 403, "FORBIDDEN")
        assert client.get(f"{path}?period=14d", headers=seed.headers()).status_code == 422

    headers = seed.headers()
    summary = client.get("/api/v1/dashboard/summary", headers=headers)
    assert summary.status_code == 200, summary.text
    assert set(_data(summary)) == SUMMARY_FIELDS
    assert _data(summary) == {
        "total_calls": 0,
        "analyzed_calls": 0,
        "completion_rate": 0.0,
        "pending_calls": 0,
        "processing_calls": 0,
        "avg_quality_score": None,
        "avg_quality_score_change": "stable",
        "low_score_calls": 0,
        "total_calls_change": 0,
    }

    for period, expected_buckets in (("7d", 7), ("30d", 6), ("90d", 6)):
        res = client.get(
            f"/api/v1/dashboard/analysis-trend?period={period}", headers=headers
        )
        assert res.status_code == 200, res.text
        data = _data(res)
        assert len(data) == expected_buckets
        assert [b["label"] for b in data] == sorted(b["label"] for b in data)
        assert all(set(b) == {"label", "completed", "pending"} for b in data)
        assert all(b["completed"] == 0 and b["pending"] == 0 for b in data)

    dist = client.get("/api/v1/dashboard/quality-distribution", headers=headers)
    assert dist.status_code == 200, dist.text
    assert _data(dist) == [
        {"label": label, "count": 0} for label in QUALITY_LABELS
    ]

    assert _data(client.get("/api/v1/dashboard/employee-ranking", headers=headers)) == []
    assert _data(client.get("/api/v1/dashboard/recent-activity", headers=headers)) == []


def test_dashboard_summary_current_previous_latest_runs_and_threshold(dashboard_env):
    client, db, _, _, seed = dashboard_env
    db.add(AppSetting(key="qc_score_threshold", value=60))
    db.commit()
    now = utc_now()

    def _run(when, status, score=None, *, attempt=1, selection=None):
        if selection is None:
            call = seed.call(started_at=when - timedelta(minutes=5))
            selection = seed.selection(call)
        return seed.run(
            selection,
            status,
            attempt=attempt,
            created_at=when,
            started_at=when,
            finished_at=when + timedelta(seconds=30),
            score=score,
        )

    current = now - timedelta(days=1)
    previous = now - timedelta(days=10)  # 7d previous window: [-14d, -7d)
    outside = now - timedelta(days=20)

    # Failed attempt 1 + completed attempt 2 for the same selection must count once.
    retried = seed.selection(seed.call(started_at=current - timedelta(minutes=5)))
    _run(current - timedelta(hours=1), "failed", attempt=1, selection=retried)
    _run(current, "completed", score=80, attempt=2, selection=retried)
    _run(current + timedelta(minutes=1), "completed", score=60)  # == threshold, not low
    _run(current + timedelta(minutes=2), "completed", score=49.99)  # < threshold, low
    _run(current + timedelta(minutes=3), "pending")
    _run(current + timedelta(minutes=4), "processing")
    _run(previous, "completed", score=70)
    _run(previous + timedelta(minutes=1), "completed", score=90)
    _run(outside, "completed", score=10)

    res = client.get("/api/v1/dashboard/summary?period=7d", headers=seed.headers())
    assert res.status_code == 200, res.text
    data = _data(res)
    assert data["total_calls"] == 5
    assert data["analyzed_calls"] == 3
    assert data["completion_rate"] == 60.0
    assert data["pending_calls"] == 1
    assert data["processing_calls"] == 1
    assert data["avg_quality_score"] == pytest.approx(63.3, abs=0.1)
    assert data["avg_quality_score_change"] == "declining"  # 63.3 vs 80.0
    assert data["low_score_calls"] == 1
    assert data["total_calls_change"] == 3  # |5 - 2|

    # With period=30d, the 20-day-old run moves into the current window.
    res30 = client.get("/api/v1/dashboard/summary?period=30d", headers=seed.headers())
    assert res30.status_code == 200
    data30 = _data(res30)
    assert data30["total_calls"] == 8
    assert data30["analyzed_calls"] == 6
    assert data30["low_score_calls"] == 2
    assert data30["avg_quality_score_change"] == "stable"  # previous window empty
    assert data30["total_calls_change"] == 8


def test_dashboard_analysis_trend_bucket_boundaries_and_empty_buckets(dashboard_env):
    client, _, _, _, seed = dashboard_env
    now = utc_now()
    # 7 daily buckets: [now-7d, now), oldest first; labels are ISO dates.
    start = now - timedelta(days=7)
    day = timedelta(days=1)

    def _at(offset, status):
        return seed.run(
            seed.selection(seed.call(started_at=offset - timedelta(minutes=1))),
            status,
            created_at=offset,
        )

    margin = timedelta(minutes=5)
    _at(start - margin, "completed")  # before window -> excluded
    # Bucket 0 (first day): one completed near start, one pending near end.
    _at(start + margin, "completed")
    _at(start + day - margin, "pending")
    # Bucket 1: just after the boundary belongs to bucket 1, not bucket 0.
    _at(start + day + margin, "completed")
    # Bucket 6 (last day): one completed, one pending.
    _at(start + 6 * day + margin, "completed")
    _at(now - margin, "pending")

    res = client.get("/api/v1/dashboard/analysis-trend?period=7d", headers=seed.headers())
    assert res.status_code == 200, res.text
    data = _data(res)
    assert len(data) == 7
    assert [b["label"] for b in data] == [
        (start + i * day).date().isoformat() for i in range(7)
    ]
    assert [(b["completed"], b["pending"]) for b in data] == [
        (1, 1),
        (1, 0),
        (0, 0),
        (0, 0),
        (0, 0),
        (0, 0),
        (1, 1),
    ]

    # A 40-day-old run appears only in 90d (buckets of 15 days), not 30d.
    old = now - timedelta(days=40)
    seed.run(seed.selection(seed.call(started_at=old)), "completed", created_at=old)
    trend30 = client.get(
        "/api/v1/dashboard/analysis-trend?period=30d", headers=seed.headers()
    )
    trend90 = client.get(
        "/api/v1/dashboard/analysis-trend?period=90d", headers=seed.headers()
    )
    assert trend30.status_code == 200 and trend90.status_code == 200
    assert len(_data(trend30)) == 6
    assert len(_data(trend90)) == 6
    assert sum(b["completed"] for b in _data(trend30)) == 4
    assert sum(b["completed"] for b in _data(trend90)) == 5
    assert _data(trend90)[3]["completed"] == 1  # [now-45d, now-30d)


def test_dashboard_quality_distribution_bucket_boundaries(dashboard_env):
    client, _, _, _, seed = dashboard_env
    now = utc_now()
    scores = [100, 90, 89.99, 80, 79.99, 70, 69.99, 50, 49.99, 0]
    for score in scores:
        created = now - timedelta(hours=1)
        run = seed.run(
            seed.selection(seed.call(started_at=created)),
            "completed",
            created_at=created,
            score=score,
        )
        assert run.id

    # Retry counts once; failed attempt has no score.
    retried = seed.selection(seed.call(started_at=now - timedelta(hours=1)))
    seed.run(retried, "failed", attempt=1, created_at=now - timedelta(hours=2))
    seed.run(retried, "completed", attempt=2, created_at=now - timedelta(hours=1),
             score=95)

    res = client.get(
        "/api/v1/dashboard/quality-distribution?period=7d", headers=seed.headers()
    )
    assert res.status_code == 200, res.text
    assert _data(res) == [
        {"label": "90-100", "count": 3},
        {"label": "80-89", "count": 2},
        {"label": "70-79", "count": 2},
        {"label": "50-69", "count": 2},
        {"label": "below-50", "count": 2},
    ]
    assert client.get(
        "/api/v1/dashboard/quality-distribution?period=90d", headers=seed.headers()
    ).status_code == 200


def test_dashboard_employee_ranking_search_order_limit_and_trend(dashboard_env):
    client, _, _, _, seed = dashboard_env
    now = utc_now()
    current = now - timedelta(days=1)
    previous = now - timedelta(days=10)
    alice = seed.new_agent("Alice Smith")
    bob = seed.new_agent("Bob Jones")
    carol = seed.new_agent("Carol Lee")
    dave = seed.new_agent("Dave Old")

    def _evaluated(agent, when, score):
        run = seed.run(
            seed.selection(seed.call(agent=agent, started_at=when - timedelta(minutes=1)),
                           agent=agent),
            "completed",
            created_at=when,
            score=score,
        )
        assert run.id

    _evaluated(alice, previous, 80)
    _evaluated(alice, current, 90)
    _evaluated(bob, previous, 75)
    _evaluated(bob, current, 75)
    _evaluated(carol, current, 60)
    _evaluated(dave, previous, 99)  # no current evaluated call -> excluded

    headers = seed.headers()
    res = client.get(
        "/api/v1/dashboard/employee-ranking?period=7d", headers=headers
    )
    assert res.status_code == 200, res.text
    data = _data(res)
    assert [row["rank"] for row in data] == [1, 2, 3]
    assert [row["agent"]["full_name"] for row in data] == [
        "Alice Smith",
        "Bob Jones",
        "Carol Lee",
    ]
    assert [row["avg_score"] for row in data] == [90.0, 75.0, 60.0]
    assert [row["trend"] for row in data] == ["improving", "stable", "stable"]
    assert [row["evaluated_calls"] for row in data] == [1, 1, 1]
    assert all(set(row["agent"]) == AGENT_FIELDS for row in data)
    assert data[0]["agent"]["employee_code"] == f"EMP-{alice.id}"

    asc = client.get(
        "/api/v1/dashboard/employee-ranking?period=7d&order=asc&limit=2",
        headers=headers,
    )
    assert asc.status_code == 200
    assert [row["agent"]["full_name"] for row in _data(asc)] == [
        "Carol Lee",
        "Bob Jones",
    ]
    assert [row["rank"] for row in _data(asc)] == [1, 2]

    desc_limited = client.get(
        "/api/v1/dashboard/employee-ranking?period=7d&limit=2", headers=headers
    )
    assert [row["agent"]["full_name"] for row in _data(desc_limited)] == [
        "Alice Smith",
        "Bob Jones",
    ]

    by_name = client.get(
        "/api/v1/dashboard/employee-ranking?period=7d&search=alice", headers=headers
    )
    assert [row["agent"]["full_name"] for row in _data(by_name)] == ["Alice Smith"]
    by_code = client.get(
        f"/api/v1/dashboard/employee-ranking?period=7d&search=EMP-{bob.id}",
        headers=headers,
    )
    assert [row["agent"]["full_name"] for row in _data(by_code)] == ["Bob Jones"]
    assert client.get(
        "/api/v1/dashboard/employee-ranking?order=sideways", headers=headers
    ).status_code == 422
    assert client.get(
        "/api/v1/dashboard/employee-ranking?limit=101", headers=headers
    ).status_code == 422


def test_dashboard_recent_activity_period_started_at_and_not_sampled(dashboard_env):
    client, _, _, _, seed = dashboard_env
    now = utc_now()
    recent = now - timedelta(hours=1)
    middle = now - timedelta(hours=2)
    old_in_window = now - timedelta(hours=3)
    outside = now - timedelta(days=40)

    completed_call = seed.call(started_at=recent)
    seed.run(
        seed.selection(completed_call),
        "completed",
        created_at=recent,
        score=88,
    )
    pending_call = seed.call(started_at=middle)
    seed.run(seed.selection(pending_call), "pending", created_at=middle)
    unsampled_call = seed.call(started_at=old_in_window)
    outside_call = seed.call(started_at=outside)

    headers = seed.headers()
    res = client.get("/api/v1/dashboard/recent-activity?period=7d", headers=headers)
    assert res.status_code == 200, res.text
    data = _data(res)
    assert [row["id"] for row in data] == [
        completed_call.id,
        pending_call.id,
        unsampled_call.id,
    ]
    assert [row["analysis_status"] for row in data] == [
        "completed",
        "pending",
        "not_sampled",
    ]
    assert data[0]["total_score"] == 88.0
    assert data[2]["slot_type"] is None
    assert all(set(row) == CALL_READ_FIELDS for row in data)

    limited = client.get(
        "/api/v1/dashboard/recent-activity?period=7d&limit=2", headers=headers
    )
    assert [row["id"] for row in _data(limited)] == [
        completed_call.id,
        pending_call.id,
    ]
    assert client.get(
        "/api/v1/dashboard/recent-activity?limit=101", headers=headers
    ).status_code == 422

    extended = client.get(
        "/api/v1/dashboard/recent-activity?period=90d", headers=headers
    )
    assert extended.status_code == 200
    assert [row["id"] for row in _data(extended)][-1] == outside_call.id
