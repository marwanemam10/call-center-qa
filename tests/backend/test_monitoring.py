"""Step 3 monitoring endpoints and latest-event stage status test."""

from datetime import timedelta

import pytest

from app.core.time import utc_now

MONITORING_PATHS = [
    "/api/v1/monitoring/summary",
    "/api/v1/monitoring/active-run",
    "/api/v1/monitoring/queue",
    "/api/v1/monitoring/activity-logs",
]
SUMMARY_FIELDS = {
    "total_in_queue",
    "pending",
    "processing",
    "completed",
    "failed",
    "avg_processing_seconds",
    "avg_wait_seconds",
}
ACTIVE_RUN_FIELDS = {
    "id",
    "call",
    "agent",
    "category",
    "slot_type",
    "current_stage_key",
    "elapsed_seconds",
    "progress_percent",
}
AGENT_FIELDS = {"id", "employee_code", "full_name"}
QUEUE_FIELDS = {
    "position",
    "call",
    "agent",
    "category",
    "waiting_seconds",
    "status",
}
LOG_FIELDS = {
    "analysis_run_id",
    "call",
    "stage_key",
    "status",
    "message",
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


def test_monitoring_auth_and_empty_database(phase2_env):
    client, _, supervisor, agent, seed = phase2_env
    for path in MONITORING_PATHS:
        _assert_error(client.get(path), 401, "UNAUTHORIZED")
        _assert_error(client.get(path, headers=seed.headers(agent)), 403, "FORBIDDEN")

    headers = seed.headers()
    summary = client.get("/api/v1/monitoring/summary", headers=headers)
    assert summary.status_code == 200, summary.text
    assert set(_data(summary)) == SUMMARY_FIELDS
    assert _data(summary) == {
        "total_in_queue": 0,
        "pending": 0,
        "processing": 0,
        "completed": 0,
        "failed": 0,
        "avg_processing_seconds": None,
        "avg_wait_seconds": None,
    }
    assert _data(client.get("/api/v1/monitoring/active-run", headers=headers)) is None
    assert _data(client.get("/api/v1/monitoring/queue", headers=headers)) == []
    assert _data(client.get("/api/v1/monitoring/activity-logs", headers=headers)) == []


def test_monitoring_summary_counts_latest_runs_and_averages(phase2_env):
    client, _, _, _, seed = phase2_env
    now = utc_now()
    sel1 = seed.selection(seed.call(started_at=now - timedelta(hours=1)))
    seed.run(sel1, "failed", attempt=1, created_at=now - timedelta(minutes=10))
    seed.run(
        sel1,
        "completed",
        attempt=2,
        created_at=now - timedelta(minutes=5),
        started_at=now - timedelta(seconds=200),
        finished_at=now - timedelta(seconds=80),  # 120s
    )
    sel2 = seed.selection(seed.call(started_at=now - timedelta(hours=1)))
    seed.run(sel2, "completed", attempt=1, created_at=now - timedelta(minutes=4),
             started_at=now - timedelta(seconds=100),
             finished_at=now - timedelta(seconds=40))  # 60s
    sel3 = seed.selection(seed.call(started_at=now - timedelta(hours=1)))
    seed.run(sel3, "pending", attempt=1, created_at=now - timedelta(seconds=60))
    sel4 = seed.selection(seed.call(started_at=now - timedelta(hours=1)))
    seed.run(sel4, "processing", attempt=1, created_at=now - timedelta(seconds=30))

    res = client.get("/api/v1/monitoring/summary", headers=seed.headers())
    assert res.status_code == 200, res.text
    data = _data(res)
    assert data["total_in_queue"] == 2
    assert (data["pending"], data["processing"]) == (1, 1)
    assert (data["completed"], data["failed"]) == (2, 0)
    assert data["avg_processing_seconds"] == pytest.approx(90.0, abs=1)
    assert data["avg_wait_seconds"] == pytest.approx(60.0, abs=2)


def test_monitoring_active_run_oldest_processing_and_progress(phase2_env):
    client, _, _, _, seed = phase2_env
    now = utc_now()
    call = seed.call(started_at=now - timedelta(hours=1))
    sel_old = seed.selection(call, slot_type="complaint")
    old = seed.run(
        sel_old,
        "processing",
        created_at=now - timedelta(seconds=40),
        started_at=now - timedelta(seconds=35),
        current_stage_key="compliance",
    )
    # Two events for the same stage: the latest one wins for progress.
    seed.event(old, "audio_preprocessing", "completed", created_at=now - timedelta(seconds=30))
    seed.event(old, "compliance", "running", created_at=now - timedelta(seconds=25),
               message="started")
    seed.event(old, "compliance", "completed", created_at=now - timedelta(seconds=20),
               message="done")
    seed.event(old, "sentiment", "failed", created_at=now - timedelta(seconds=15))

    sel_new = seed.selection(seed.call(started_at=now - timedelta(hours=1)))
    seed.run(sel_new, "processing", created_at=now - timedelta(seconds=10))

    res = client.get("/api/v1/monitoring/active-run", headers=seed.headers())
    assert res.status_code == 200, res.text
    data = _data(res)
    assert set(data) == ACTIVE_RUN_FIELDS
    assert data["id"] == old.id
    assert data["call"] == {"id": call.id, "call_code": f"CALL-{call.id}"}
    assert set(data["agent"]) == AGENT_FIELDS
    assert data["agent"]["employee_code"] == f"EMP-{seed.agent.id}"
    assert data["agent"]["full_name"] == seed.agent.full_name
    assert data["category"] == "Cards"
    assert data["slot_type"] == "complaint"
    assert data["current_stage_key"] == "compliance"
    assert data["elapsed_seconds"] >= 30
    assert data["progress_percent"] == pytest.approx(100 * 2 / 12, abs=0.1)


def test_monitoring_queue_oldest_first_and_limit(phase2_env):
    client, _, _, _, seed = phase2_env
    now = utc_now()
    runs = []
    for seconds in (300, 200, 100):
        sel = seed.selection(seed.call(started_at=now - timedelta(hours=1)))
        runs.append(
            seed.run(sel, "pending", created_at=now - timedelta(seconds=seconds))
        )

    headers = seed.headers()
    res = client.get("/api/v1/monitoring/queue", headers=headers)
    assert res.status_code == 200, res.text
    data = _data(res)
    assert isinstance(data, list) and len(data) == 3
    assert [item["position"] for item in data] == [1, 2, 3]
    assert [item["call"]["id"] for item in data] == [
        r.call_selection.call_id for r in runs
    ]
    assert all(set(item) == QUEUE_FIELDS for item in data)
    assert all(item["status"] == "pending" for item in data)
    assert [item["waiting_seconds"] for item in data] == pytest.approx(
        [300, 200, 100], abs=2
    )

    limited = client.get("/api/v1/monitoring/queue?limit=2", headers=headers)
    assert limited.status_code == 200
    assert [item["position"] for item in _data(limited)] == [1, 2]
    assert len(_data(limited)) == 2
    assert client.get("/api/v1/monitoring/queue?limit=101", headers=headers).status_code == 422


def test_monitoring_activity_logs_order_filter_and_limit(phase2_env):
    client, _, _, _, seed = phase2_env
    now = utc_now()
    call = seed.call(started_at=now - timedelta(hours=1))
    run1 = seed.run(seed.selection(call), "completed", created_at=now - timedelta(minutes=10))
    run2 = seed.run(
        seed.selection(seed.call(started_at=now - timedelta(hours=1))),
        "processing",
        created_at=now - timedelta(minutes=5),
    )
    t = now - timedelta(minutes=4)
    e1 = seed.event(run1, "audio_preprocessing", "completed", created_at=t, message="first")
    e2 = seed.event(run1, "compliance", "running", created_at=t, message="second")
    e3 = seed.event(run2, "transcription", "failed", created_at=t + timedelta(seconds=1),
                    message="third")

    res = client.get("/api/v1/monitoring/activity-logs", headers=seed.headers())
    assert res.status_code == 200, res.text
    data = _data(res)
    assert [e["analysis_run_id"] for e in data] == [run2.id, run1.id, run1.id]
    assert [e["message"] for e in data] == ["third", "second", "first"]
    assert all(set(e) == LOG_FIELDS for e in data)
    assert data[0]["call"] == {
        "id": e3.analysis_run.call_selection.call_id,
        "call_code": f"CALL-{e3.analysis_run.call_selection.call_id}",
    }

    filtered = client.get(
        f"/api/v1/monitoring/activity-logs?analysis_run_id={run1.id}&limit=1",
        headers=seed.headers(),
    )
    assert filtered.status_code == 200
    assert [e["analysis_run_id"] for e in _data(filtered)] == [run1.id]
    assert _data(filtered)[0]["message"] == "second"  # tie on created_at -> id DESC
    assert client.get(
        "/api/v1/monitoring/activity-logs?limit=101", headers=seed.headers()
    ).status_code == 422


def test_analysis_run_stages_shows_latest_event_per_stage(phase2_env):
    client, _, _, _, seed = phase2_env
    now = utc_now()
    run = seed.run(
        seed.selection(seed.call(started_at=now - timedelta(hours=1))),
        "processing",
        created_at=now - timedelta(minutes=5),
    )
    seed.event(run, "compliance", "running", created_at=now - timedelta(minutes=4),
               message="started")
    seed.event(run, "compliance", "completed", created_at=now - timedelta(minutes=3),
               message="finished")
    seed.event(run, "audio_preprocessing", "completed", created_at=now - timedelta(minutes=5),
               message="audio ok")

    res = client.get(f"/api/v1/analysis-runs/{run.id}/stages", headers=seed.headers())
    assert res.status_code == 200, res.text
    stages = {s["stage_key"]: s for s in _data(res)}
    assert len(stages) == 12
    assert stages["compliance"]["status"] == "completed"
    assert stages["compliance"]["message"] == "finished"
    assert stages["audio_preprocessing"]["status"] == "completed"
    assert stages["transcription"]["status"] == "waiting"
    assert stages["transcription"]["message"] is None
