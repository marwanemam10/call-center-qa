"""Phase 2 Step 1 (notifications) and Step 2 (pipeline stages) endpoints."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import event

from app.core.pipeline_stages import PIPELINE_STAGES
from app.core.security import create_access_token, hash_password
from app.db.base import Base
from app.db.session import get_db
from app.models.system import Notification
from app.models.user import User
from app.services.monitoring_service import list_pipeline_stages

BASE_TIME = datetime(2026, 12, 27, 9, 0, tzinfo=timezone.utc)
NOTIFICATION_FIELDS = {
    "id",
    "type",
    "title",
    "message",
    "entity_type",
    "entity_id",
    "is_read",
    "created_at",
}
STAGE_FIELDS = {"stage_key", "name", "group", "description", "order"}


def _setup(env):
    client, supervisor, agent = env
    db = next(client.app.dependency_overrides[get_db]())
    Base.metadata.create_all(db.get_bind(), tables=[Notification.__table__])

    other = User(
        email="supervisor2@test.com",
        password_hash=hash_password("sup2-secret"),
        full_name="Supervisor Two",
        role="supervisor",
        is_active=True,
    )
    db.add(other)
    db.commit()

    def _headers(user):
        return {"Authorization": f"Bearer {create_access_token(user.id)}"}

    return (
        client,
        db,
        supervisor,
        other,
        _headers(supervisor),
        _headers(other),
        _headers(agent),
    )


def _seed(
    db,
    user_id: int,
    *,
    title: str,
    minutes: int,
    is_read: bool = False,
    read_at: datetime | None = None,
    notification_type: str = "low_score_call",
) -> Notification:
    row = Notification(
        user_id=user_id,
        type=notification_type,
        title=title,
        message=f"Message for {title}",
        entity_type="call",
        entity_id=minutes,
        is_read=is_read,
        read_at=read_at,
        created_at=BASE_TIME + timedelta(minutes=minutes),
    )
    db.add(row)
    db.commit()
    return row


def _parse_dt(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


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
    return body["data"]


def test_auth_and_supervisor_required(env):
    client, _, _, _, _, _, agent_headers = _setup(env)
    requests = [
        ("get", "/api/v1/notifications"),
        ("get", "/api/v1/notifications/unread-count"),
        ("post", "/api/v1/notifications/1/read"),
        ("post", "/api/v1/notifications/read-all"),
        ("get", "/api/v1/monitoring/pipeline-stages"),
    ]
    for method, path in requests:
        _assert_error(getattr(client, method)(path), 401, "UNAUTHORIZED")
        _assert_error(
            getattr(client, method)(path, headers=agent_headers), 403, "FORBIDDEN"
        )


def test_list_notifications_filter_order_and_pagination(env):
    client, db, supervisor, other, headers, _, _ = _setup(env)
    n1 = _seed(db, supervisor.id, title="N1", minutes=10, is_read=True)
    n2 = _seed(db, supervisor.id, title="N2", minutes=20)
    n3 = _seed(db, supervisor.id, title="N3", minutes=20)  # tie on created_at
    n4 = _seed(db, supervisor.id, title="N4", minutes=40, is_read=True)
    n5 = _seed(db, supervisor.id, title="N5", minutes=50)
    _seed(db, other.id, title="Other", minutes=60)

    res = client.get("/api/v1/notifications", headers=headers)
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["success"] is True
    assert (data["meta"]["totalItems"], data["meta"]["page"], data["meta"]["limit"]) == (5, 1, 20)
    assert (5 + 20 - 1) // 20 == data["meta"]["totalPages"]
    assert [item["id"] for item in data["data"]] == [
        n5.id,
        n4.id,
        n3.id,
        n2.id,
        n1.id,
    ]
    assert all(set(item) == NOTIFICATION_FIELDS for item in data["data"])
    first = data["data"][0]
    assert (first["title"], first["type"], first["message"]) == (
        "N5",
        "low_score_call",
        "Message for N5",
    )
    assert (first["entity_type"], first["entity_id"], first["is_read"]) == (
        "call",
        50,
        False,
    )
    assert _parse_dt(first["created_at"]) == n5.created_at

    read_res = client.get("/api/v1/notifications?is_read=true", headers=headers)
    assert [i["id"] for i in read_res.json()["data"]] == [n4.id, n1.id]
    assert read_res.json()["meta"]["totalItems"] == 2

    unread_res = client.get("/api/v1/notifications?is_read=false", headers=headers)
    assert [i["id"] for i in unread_res.json()["data"]] == [n5.id, n3.id, n2.id]
    assert unread_res.json()["meta"]["totalItems"] == 3

    page_res = client.get(
        "/api/v1/notifications?page=2&page_size=2", headers=headers
    )
    paged = page_res.json()
    assert paged["success"] is True
    assert (paged["meta"]["totalItems"], paged["meta"]["page"], paged["meta"]["limit"]) == (5, 2, 2)
    assert paged["meta"]["totalPages"] == 3
    assert [i["id"] for i in paged["data"]] == [n3.id, n2.id]


def test_unread_count_and_mark_read_twice(env):
    client, db, supervisor, other, headers, _, _ = _setup(env)
    n1 = _seed(db, supervisor.id, title="N1", minutes=10)
    original_read_at = BASE_TIME + timedelta(minutes=5)
    n2 = _seed(
        db,
        supervisor.id,
        title="N2",
        minutes=20,
        is_read=True,
        read_at=original_read_at,
    )
    _seed(db, other.id, title="Other", minutes=30)

    assert client.get(
        "/api/v1/notifications/unread-count", headers=headers
    ).json() == {
        "success": True,
        "message": "Operation completed successfully",
        "data": {"unread_count": 1},
        "meta": None,
    }

    first = client.post(f"/api/v1/notifications/{n1.id}/read", headers=headers)
    assert first.status_code == 200, first.text
    body = first.json()
    assert body["success"] is True and body["meta"] is None
    assert set(body["data"]) == NOTIFICATION_FIELDS
    assert body["data"]["id"] == n1.id and body["data"]["is_read"] is True
    db.expire_all()
    saved_read_at = db.get(Notification, n1.id).read_at
    assert saved_read_at is not None
    assert saved_read_at >= datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(
        minutes=1
    )
    assert client.get(
        "/api/v1/notifications/unread-count", headers=headers
    ).json()["data"] == {"unread_count": 0}

    second = client.post(f"/api/v1/notifications/{n1.id}/read", headers=headers)
    assert second.status_code == 200, second.text
    db.expire_all()
    assert db.get(Notification, n1.id).read_at == saved_read_at

    already = client.post(f"/api/v1/notifications/{n2.id}/read", headers=headers)
    assert already.status_code == 200, already.text
    db.expire_all()
    assert db.get(Notification, n2.id).read_at == original_read_at.replace(tzinfo=None)


def test_mark_read_other_user_returns_404_and_leaves_row_unchanged(env):
    client, db, supervisor, other, headers, other_headers, _ = _setup(env)
    theirs = _seed(db, other.id, title="Theirs", minutes=10)

    _assert_error(
        client.post(f"/api/v1/notifications/{theirs.id}/read", headers=headers),
        404,
        "NOTIFICATION_NOT_FOUND",
    )
    _assert_error(
        client.post("/api/v1/notifications/999999/read", headers=headers),
        404,
        "NOTIFICATION_NOT_FOUND",
    )

    db.expire_all()
    row = db.get(Notification, theirs.id)
    assert row is not None
    assert row.is_read is False and row.read_at is None

    # The owner can still read their own notification.
    res = client.post(
        f"/api/v1/notifications/{theirs.id}/read", headers=other_headers
    )
    assert res.status_code == 200 and res.json()["data"]["is_read"] is True


def test_read_all_updates_only_current_user_with_one_bulk_update(env):
    client, db, supervisor, other, headers, other_headers, _ = _setup(env)
    own1 = _seed(db, supervisor.id, title="Own1", minutes=10)
    own2 = _seed(db, supervisor.id, title="Own2", minutes=20)
    original_read_at = BASE_TIME + timedelta(minutes=5)
    own_read = _seed(
        db,
        supervisor.id,
        title="OwnRead",
        minutes=30,
        is_read=True,
        read_at=original_read_at,
    )
    other1 = _seed(db, other.id, title="Other1", minutes=40)
    other2 = _seed(db, other.id, title="Other2", minutes=50)

    statements: list[str] = []

    def _listener(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    engine = db.get_bind()
    event.listen(engine, "before_cursor_execute", _listener)
    try:
        res = client.post("/api/v1/notifications/read-all", headers=headers)
    finally:
        event.remove(engine, "before_cursor_execute", _listener)

    assert res.status_code == 200, res.text
    assert res.json() == {
        "success": True,
        "message": "Operation completed successfully",
        "data": {"unread_count": 0},
        "meta": None,
    }
    assert len([s for s in statements if s.lstrip().upper().startswith("UPDATE")]) == 1

    assert client.get(
        "/api/v1/notifications/unread-count", headers=headers
    ).json()["data"] == {"unread_count": 0}
    assert client.get(
        "/api/v1/notifications/unread-count", headers=other_headers
    ).json()["data"] == {"unread_count": 2}

    db.expire_all()
    assert all(db.get(Notification, i).is_read is True for i in (own1.id, own2.id))
    assert db.get(Notification, own1.id).read_at is not None
    assert db.get(Notification, own_read.id).read_at == original_read_at.replace(
        tzinfo=None
    )
    assert all(
        db.get(Notification, i).is_read is False
        and db.get(Notification, i).read_at is None
        for i in (other1.id, other2.id)
    )


def test_pipeline_stages_returns_12_definitions_in_order(env):
    client, db, _, _, headers, _, _ = _setup(env)
    res = client.get("/api/v1/monitoring/pipeline-stages", headers=headers)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["success"] is True and body["meta"] is None
    stages = body["data"]
    assert isinstance(stages, list) and len(stages) == 12
    assert all(set(stage) == STAGE_FIELDS for stage in stages)
    assert [stage["order"] for stage in stages] == list(range(1, 13))
    assert stages == [
        {
            "stage_key": s.stage_key,
            "name": s.name,
            "group": s.group,
            "description": s.description,
            "order": s.order,
        }
        for s in sorted(PIPELINE_STAGES, key=lambda s: s.order)
    ]

    statements: list[str] = []

    def _listener(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    engine = db.get_bind()
    event.listen(engine, "before_cursor_execute", _listener)
    try:
        assert [s.model_dump() for s in list_pipeline_stages()] == stages
    finally:
        event.remove(engine, "before_cursor_execute", _listener)
    assert statements == []
