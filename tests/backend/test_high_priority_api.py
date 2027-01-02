"""High-priority API changes: auth, schema validation, filters/search and reference shapes."""

from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import create_access_token, hash_password
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.evaluation import EvaluationScore, KPI
from app.models.ticket import TicketCategory, TicketSubcategory
from app.models.user import User
from app.schemas.call import AnalysisStatusLiteral, CallRead
from app.schemas.ticket import TicketCreate, ResolutionStatusLiteral
from app.schemas.user import RoleLiteral, UserRead


def _db_from_client(client: TestClient) -> Session:
    return next(client.app.dependency_overrides[get_db]())


def _login(client: TestClient, email="supervisor@test.com", password="sup-secret"):
    return client.post("/api/v1/auth/login", json={"email": email, "password": password})


def _auth_headers(client: TestClient) -> dict[str, str]:
    token = _login(client).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _assert_error(res, status_code: int, code: str):
    assert res.status_code == status_code, res.text
    body = res.json()["error"]
    assert body["code"] == code
    assert isinstance(body["details"], list)
    assert body["request_id"] == res.headers["X-Request-ID"]
    return body


def test_login_validation_and_malformed_json_return_422(env):
    client, _, _ = env
    bad_requests = [
        {"content": b"", "headers": {"Content-Type": "application/json"}},
        {"content": b"{not json", "headers": {"Content-Type": "application/json"}},
        {"content": b"[]", "headers": {"Content-Type": "application/json"}},
        {"content": b"null", "headers": {"Content-Type": "application/json"}},
        {"json": {}},
        {"json": {"email": "", "password": ""}},
        {"json": {"email": "   ", "password": "sup-secret"}},
        {"json": {"email": "supervisor@test.com", "password": "   "}},
        {"json": {"email": "supervisor@test.com"}},
    ]
    for kwargs in bad_requests:
        res = client.post("/api/v1/auth/login", **kwargs)
        _assert_error(res, 422, "VALIDATION_ERROR")


def test_login_enforces_supervisor_and_active_user(env):
    client, supervisor, agent = env
    db = _db_from_client(client)

    # Valid credentials for an agent -> 403 (supervisor-only interactive role).
    _assert_error(
        _login(client, email=agent.email, password="agent-secret"), 403, "FORBIDDEN"
    )

    supervisor.is_active = False
    db.commit()
    _assert_error(_login(client), 403, "FORBIDDEN")

    # An existing access token for a now-inactive user is also forbidden.
    token = create_access_token(supervisor.id)
    _assert_error(
        client.get(
            "/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}
        ),
        403,
        "FORBIDDEN",
    )


def test_refresh_rejects_inactive_or_non_supervisor_user(env):
    client, supervisor, agent = env
    db = _db_from_client(client)

    pair = _login(client).json()
    supervisor.is_active = False
    db.commit()
    _assert_error(
        client.post(
            "/api/v1/auth/refresh", json={"refresh_token": pair["refresh_token"]}
        ),
        403,
        "FORBIDDEN",
    )

    # A refresh token issued while supervisor, later demoted to agent -> 403.
    supervisor.is_active = True
    agent.role = "supervisor"
    db.commit()
    demoted_pair = client.post(
        "/api/v1/auth/login", json={"email": agent.email, "password": "agent-secret"}
    ).json()
    agent.role = "agent"
    db.commit()
    _assert_error(
        client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": demoted_pair["refresh_token"]},
        ),
        403,
        "FORBIDDEN",
    )


def test_logout_optional_token_and_ownership(env):
    client, _, _ = env
    db = _db_from_client(client)
    other = User(
        email="other-sup@test.com",
        password_hash=hash_password("other-secret"),
        full_name="Other Supervisor",
        role="supervisor",
        is_active=True,
    )
    db.add(other)
    db.commit()

    first = _login(client).json()
    second = _login(client).json()
    other_pair = _login(client, email=other.email, password="other-secret").json()
    headers = {"Authorization": f"Bearer {first['access_token']}"}

    # Foreign refresh token -> 403, and the other user's token stays usable.
    _assert_error(
        client.post(
            "/api/v1/auth/logout",
            json={"refresh_token": other_pair["refresh_token"]},
            headers=headers,
        ),
        403,
        "FORBIDDEN",
    )
    rotated_other = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": other_pair["refresh_token"]},
    )
    assert rotated_other.status_code == 200
    other_pair = rotated_other.json()

    # Unknown token -> 401.
    _assert_error(
        client.post(
            "/api/v1/auth/logout",
            json={"refresh_token": "unknown-token"},
            headers=headers,
        ),
        401,
        "UNAUTHORIZED",
    )

    # Explicit owned token revokes only that token.
    assert (
        client.post(
            "/api/v1/auth/logout",
            json={"refresh_token": first["refresh_token"]},
            headers=headers,
        ).status_code
        == 204
    )
    _assert_error(
        client.post(
            "/api/v1/auth/refresh", json={"refresh_token": first["refresh_token"]}
        ),
        401,
        "UNAUTHORIZED",
    )
    assert (
        client.post(
            "/api/v1/auth/refresh", json={"refresh_token": second["refresh_token"]}
        ).status_code
        == 200
    )

    # No body / {} / null revokes all remaining tokens of the current user only.
    third = _login(client).json()
    fourth = _login(client).json()
    assert (
        client.post("/api/v1/auth/logout", headers=headers).status_code == 204
    )
    for pair in (third, fourth):
        _assert_error(
            client.post(
                "/api/v1/auth/refresh", json={"refresh_token": pair["refresh_token"]}
            ),
            401,
            "UNAUTHORIZED",
        )
    assert (
        client.post(
            "/api/v1/auth/refresh", json={"refresh_token": other_pair["refresh_token"]}
        ).status_code
        == 200
    )

    fifth = _login(client).json()
    assert (
        client.post(
            "/api/v1/auth/logout", json={}, headers=headers
        ).status_code
        == 204
    )
    _assert_error(
        client.post(
            "/api/v1/auth/refresh", json={"refresh_token": fifth["refresh_token"]}
        ),
        401,
        "UNAUTHORIZED",
    )


def test_literal_role_resolution_status_and_analysis_status(env, selection_env):
    client, supervisor, agent = env
    headers = _auth_headers(client)

    # Literal annotations on response schemas.
    assert set(RoleLiteral.__args__) == {"agent", "supervisor"}
    assert set(ResolutionStatusLiteral.__args__) == {"open", "resolved", "escalated"}
    assert set(AnalysisStatusLiteral.__args__) == {
        "not_sampled",
        "pending",
        "processing",
        "completed",
        "failed",
    }
    assert UserRead.model_fields["role"].annotation is RoleLiteral
    assert CallRead.model_fields["analysis_status"].annotation is AnalysisStatusLiteral
    assert TicketCreate.model_fields["resolution_status"].annotation is ResolutionStatusLiteral

    for url, param, bad_value in [
        ("/api/v1/users", "role", "admin"),
        ("/api/v1/tickets", "resolution_status", "closed"),
        ("/api/v1/calls", "analysis_status", "queued"),
    ]:
        _assert_error(client.get(f"{url}?{param}={bad_value}", headers=headers), 422, "VALIDATION_ERROR")

    _assert_error(
        client.post(
            "/api/v1/tickets",
            json={"subcategory_id": 1, "resolution_status": "closed"},
            headers={"X-API-Key": settings.API_KEY},
        ),
        422,
        "VALIDATION_ERROR",
    )

    # Valid literal values work.
    assert client.get("/api/v1/users?role=supervisor", headers=headers).json()["total"] == 1
    assert client.get("/api/v1/tickets?resolution_status=resolved", headers=headers).status_code == 200
    assert client.get("/api/v1/calls?analysis_status=not_sampled", headers=headers).status_code == 200
    assert supervisor.id != agent.id


def test_sort_validation_on_all_sortable_endpoints(selection_env):
    client, db, _ = selection_env
    Base.metadata.create_all(db.get_bind(), tables=[EvaluationScore.__table__])
    headers = _auth_headers(client)
    for url in ("/api/v1/users", "/api/v1/calls", "/api/v1/analysis-runs"):
        res = client.get(f"{url}?sort=unknown_field", headers=headers)
        _assert_error(res, 422, "VALIDATION_ERROR")
        assert res.json()["error"]["details"]
        assert client.get(f"{url}?sort=-id" if "users" in url else url, headers=headers).status_code == 200


def test_filter_range_validation(selection_env):
    client, _, _ = selection_env
    headers = _auth_headers(client)

    _assert_error(
        client.get("/api/v1/calls?score_min=80&score_max=50", headers=headers),
        422,
        "INVALID_SCORE_RANGE",
    )
    for url in ("/api/v1/calls", "/api/v1/analysis-runs", "/api/v1/shifts"):
        _assert_error(
            client.get(
                f"{url}?date_from=2026-12-28&date_to=2026-12-27", headers=headers
            ),
            422,
            "INVALID_DATE_RANGE",
        )


def test_search_users_and_calls_by_name_or_employee_code(selection_env):
    client, _, agent = selection_env
    headers = _auth_headers(client)
    supervisor_id = client.get("/api/v1/auth/me", headers=headers).json()["id"]

    by_code = client.get(f"/api/v1/users?search=EMP-{agent.id}", headers=headers)
    assert by_code.status_code == 200
    assert by_code.json()["total"] == 1
    assert by_code.json()["items"][0]["id"] == agent.id

    sup_code = client.get(f"/api/v1/users?search=EMP-{supervisor_id}", headers=headers)
    assert sup_code.json()["total"] == 1
    assert sup_code.json()["items"][0]["id"] == supervisor_id

    assert client.get("/api/v1/users?search=EMP-99999", headers=headers).json()["total"] == 0
    assert client.get("/api/v1/users?search=Agent", headers=headers).json()["total"] == 1

    by_agent_code = client.get(f"/api/v1/calls?agent=EMP-{agent.id}", headers=headers)
    assert by_agent_code.status_code == 200
    assert by_agent_code.json()["total"] == 3

    by_agent_name = client.get("/api/v1/calls?agent=Agent", headers=headers)
    assert by_agent_name.json()["total"] == 3

    assert client.get("/api/v1/calls?agent=EMP-99999", headers=headers).json()["total"] == 0


def test_reference_schemas_include_kpi_fields_and_subcategory_is_active(env):
    client, _, _ = env
    db = _db_from_client(client)
    Base.metadata.create_all(
        db.get_bind(),
        tables=[
            KPI.__table__,
            TicketCategory.__table__,
            TicketSubcategory.__table__,
        ],
    )
    db.add_all(
        [
            KPI(id=1, name="Compliance", weight=Decimal("50.00"), is_active=True),
            KPI(id=2, name="Sentiment", weight=Decimal("25.00"), is_active=False),
            TicketCategory(id=1, name="Cards"),
            TicketSubcategory(
                id=1,
                category_id=1,
                name="Card Issue",
                avg_duration_min=Decimal("5.00"),
                target_duration_min=Decimal("4.00"),
                is_active=True,
            ),
            TicketSubcategory(
                id=2,
                category_id=1,
                name="Old Issue",
                avg_duration_min=Decimal("3.00"),
                target_duration_min=Decimal("3.00"),
                is_active=False,
            ),
        ]
    )
    db.commit()

    headers = _auth_headers(client)
    kpis = client.get("/api/v1/kpis", headers=headers)
    assert kpis.status_code == 200
    kpi_data = kpis.json()

    assert kpi_data["total"] == 2
    assert len(kpi_data["items"]) == 2
    assert kpi_data["page"] == 1
    assert kpi_data["page_size"] == 20
    for item in kpi_data["items"]:
        assert set(item) == {"id", "name", "weight", "is_active"}
        assert isinstance(item["is_active"], bool)
        assert isinstance(item["weight"], (int, float))

    only_active = client.get("/api/v1/kpis?is_active=true", headers=headers)

    assert only_active.status_code == 200

    active_data = only_active.json()

    assert active_data["total"] == 1
    assert len(active_data["items"]) == 1
    assert [k["id"] for k in active_data["items"]] == [1]

    categories = client.get("/api/v1/ticket-categories", headers=headers)
    assert categories.status_code == 200
    subs = categories.json()[0]["subcategories"]
    assert {s["id"]: s["is_active"] for s in subs} == {1: True, 2: False}
    assert all(isinstance(s["is_active"], bool) for s in subs)
