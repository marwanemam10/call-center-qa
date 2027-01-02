from app.core.config import settings
from app.core.security import create_access_token


def _login(client, email="supervisor@test.com", password="sup-secret"):
    return client.post("/api/v1/auth/login", json={"email": email, "password": password})


def test_login_and_me(env):
    client, supervisor, _ = env
    res = _login(client)
    assert res.status_code == 200
    assert res.headers.get("X-Request-ID")
    pair = res.json()
    assert pair["success"] is True
    assert pair["message"] == "Operation completed successfully"
    assert pair["meta"] is None
    assert pair["data"]["token_type"] == "bearer"
    assert pair["data"]["access_token"] and pair["data"]["refresh_token"]

    me = client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {pair['data']['access_token']}"}
    )
    assert me.status_code == 200
    assert me.json() == {
        "success": True,
        "message": "Operation completed successfully",
        "data": {
            "id": supervisor.id,
            "full_name": supervisor.full_name,
            "email": supervisor.email,
            "role": "supervisor",
        },
        "meta": None,
    }
    assert "employee_code" not in me.json()["data"]


def test_login_bad_credentials_uses_error_contract(env):
    client, _, _ = env
    res = _login(client, password="wrong")
    assert res.status_code == 401
    body = res.json()
    assert body["success"] is False
    assert body["data"] is None and body["meta"] is None
    assert body["message"] == "Invalid email or password."
    assert body["error"]["code"] == "UNAUTHORIZED"
    assert body["error"]["details"] == []
    assert body["error"]["request_id"] == res.headers["X-Request-ID"]
    assert res.headers.get("WWW-Authenticate") == "Bearer"


def test_refresh_rotates_and_revokes_old_token(env):
    client, _, _ = env
    first = _login(client).json()["data"]
    second = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": first["refresh_token"]}
    )
    assert second.status_code == 200
    assert second.json()["data"]["refresh_token"] != first["refresh_token"]

    reused = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": first["refresh_token"]}
    )
    assert reused.status_code == 401
    assert reused.json()["error"]["code"] == "UNAUTHORIZED"


def test_logout_revokes_refresh_token(env):
    client, _, _ = env
    pair = _login(client).json()["data"]
    headers = {"Authorization": f"Bearer {pair['access_token']}"}

    res = client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": pair["refresh_token"]},
        headers=headers,
    )
    assert res.status_code == 204

    refresh = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": pair["refresh_token"]}
    )
    assert refresh.status_code == 401


def test_protected_routes_require_jwt(env):
    client, _, _ = env
    res = client.get("/api/v1/auth/me")
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "UNAUTHORIZED"

    bad = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer invalid"})
    assert bad.status_code == 401


def test_agent_cannot_use_supervisor_routes(env):
    client, _, agent = env
    token = create_access_token(agent.id)
    res = client.get("/api/v1/users", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "FORBIDDEN"


def test_users_list_filters_and_detail(env):
    client, supervisor, agent = env
    token = _login(client).json()["data"]["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    all_users = client.get("/api/v1/users", headers=headers)
    assert all_users.status_code == 200
    data = all_users.json()
    assert data["meta"]["totalItems"] == 2
    assert len(data["data"]) == 2
    assert "employee_code" not in data["data"][0]

    agents = client.get("/api/v1/users?role=agent&search=Agent", headers=headers)
    assert agents.status_code == 200
    assert agents.json()["meta"]["totalItems"] == 1
    assert agents.json()["data"][0]["id"] == agent.id

    one = client.get(f"/api/v1/users/{supervisor.id}", headers=headers)
    assert one.status_code == 200
    assert one.json()["data"]["email"] == supervisor.email

    missing = client.get("/api/v1/users/999999", headers=headers)
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "USER_NOT_FOUND"


def test_settings_defaults_update_and_validation(env):
    client, _, _ = env
    token = _login(client).json()["data"]["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    current = client.get("/api/v1/settings", headers=headers)
    assert current.status_code == 200
    assert current.json() == {
        "success": True,
        "message": "Operation completed successfully",
        "data": {
            "qc_score_threshold": 50.0,
            "business_timezone": "Africa/Cairo",
            "week_start_day": "sunday",
        },
        "meta": None,
    }

    updated = client.put(
        "/api/v1/settings/qc_score_threshold",
        json={"value": 45},
        headers=headers,
    )
    assert updated.status_code == 200
    assert updated.json()["data"]["qc_score_threshold"] == 45.0

    assert (
        client.put(
            "/api/v1/settings/business_timezone",
            json={"value": "Europe/London"},
            headers=headers,
        ).status_code
        == 200
    )
    assert (
        client.put(
            "/api/v1/settings/week_start_day",
            json={"value": "Monday"},
            headers=headers,
        ).json()["data"]["week_start_day"]
        == "monday"
    )

    for key, value, expected_code in [
        ("qc_score_threshold", 101, "VALIDATION_ERROR"),
        ("business_timezone", "Mars/Olympus", "VALIDATION_ERROR"),
        ("week_start_day", "funday", "VALIDATION_ERROR"),
        ("unknown_key", 1, "VALIDATION_ERROR"),
    ]:
        bad = client.put(f"/api/v1/settings/{key}", json={"value": value}, headers=headers)
        assert bad.status_code == 422
        assert bad.json()["error"]["code"] == expected_code
        assert bad.json()["error"]["request_id"] == bad.headers["X-Request-ID"]


def test_ingestion_requires_service_key(env):
    client, _, _ = env
    no_key = client.post("/api/v1/calls", json={})
    assert no_key.status_code == 401
    assert no_key.json()["error"]["code"] == "UNAUTHORIZED"

    bad_key = client.post(
        "/api/v1/calls", json={}, headers={"X-API-Key": "wrong"}
    )
    assert bad_key.status_code == 401

    good_key = client.post(
        "/api/v1/calls", json={}, headers={"X-API-Key": settings.API_KEY}
    )
    assert good_key.status_code == 422
    assert good_key.json()["error"]["code"] == "VALIDATION_ERROR"


def test_oauth2_password_form_login_authorizes_protected_routes(env):
    client, supervisor, _ = env
    res = client.post(
        "/api/v1/auth/login",
        data={
            "grant_type": "password",
            "username": supervisor.email,
            "password": "sup-secret",
            "scope": "",
            "client_id": "",
            "client_secret": "",
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["success"] is True
    assert body["data"]["token_type"] == "bearer"
    assert body["data"]["access_token"]

    headers = {"Authorization": f"Bearer {body['data']['access_token']}"}
    users = client.get("/api/v1/users", headers=headers)
    assert users.status_code == 200
    assert users.json()["meta"]["totalItems"] == 2

    me = client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["data"]["email"] == supervisor.email

    missing = client.post(
        "/api/v1/auth/login",
        data={"grant_type": "password", "username": supervisor.email},
    )
    assert missing.status_code == 422
    assert missing.json()["error"]["code"] == "VALIDATION_ERROR"


def test_single_health_endpoint_at_root(env):
    client, _, _ = env
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok"}
    assert client.get("/api/v1/health").status_code == 404


def test_404_error_shape(env):
    client, _, _ = env
    res = client.get("/api/v1/no-such-endpoint")
    assert res.status_code == 404
    body = res.json()
    assert body["success"] is False
    assert body["message"] == "Not Found"
    assert body["data"] is None and body["meta"] is None
    assert body["error"]["code"] == "NOT_FOUND"
    assert body["error"]["details"] == []
    assert body["error"]["request_id"] == res.headers["X-Request-ID"]
    assert res.headers.get("X-Request-ID")
