"""Regression coverage for the unified /api/v1 response contract.

Excluded by agreement: GET /, GET /health, GET /health/ready, and the 204
POST /api/v1/auth/logout response (no body).
"""

import pytest
from fastapi import Request

from app.core.config import settings
from app.core.errors import ConflictError, NotFoundError, UnauthorizedError
from app.core.request_id import REQUEST_ID_HEADER
from app.main import app
from app.schemas.common import COMMON_ERROR_RESPONSES, PaginationMeta

SUCCESS_KEYS = {"success", "message", "data", "meta"}
ERROR_KEYS = {"success", "message", "data", "meta", "error"}
ERROR_BODY_KEYS = {"code", "details", "request_id"}


def _assert_success(body, *, paginated=False):
    assert set(body) == SUCCESS_KEYS
    assert body["success"] is True
    assert body["message"] == "Operation completed successfully"
    if paginated:
        assert set(body["meta"]) == {"page", "limit", "totalItems", "totalPages"}
    else:
        assert body["meta"] is None


def _assert_error(response, status_code=None, code=None, message=None):
    if status_code is not None:
        assert response.status_code == status_code, response.text
    body = response.json()
    assert set(body) == ERROR_KEYS
    assert body["success"] is False
    assert body["data"] is None
    assert body["meta"] is None
    if message is not None:
        assert body["message"] == message
    assert set(body["error"]) == ERROR_BODY_KEYS
    if code is not None:
        assert body["error"]["code"] == code
    assert isinstance(body["error"]["details"], list)
    assert body["error"]["request_id"]
    assert response.headers[REQUEST_ID_HEADER] == body["error"]["request_id"]
    return body


def _auth_headers(client):
    token = client.post(
        "/api/v1/auth/login",
        json={"email": "supervisor@test.com", "password": "sup-secret"},
    ).json()["data"]["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_openapi_documents_unified_contract_for_every_api_v1_route():
    spec = app.openapi()
    schemas = spec["components"]["schemas"]
    assert set(schemas["ErrorResponse"]["properties"]) == ERROR_KEYS
    assert set(schemas["ErrorBody"]["properties"]) == ERROR_BODY_KEYS
    assert set(schemas["PaginationMeta"]["properties"]) == {
        "page",
        "limit",
        "totalItems",
        "totalPages",
    }
    assert schemas["ApiResponse_TokenPair_"]["properties"]["meta"]["anyOf"][0]["$ref"] == (
        "#/components/schemas/PaginationMeta"
    )

    for path, methods in spec["paths"].items():
        if not path.startswith("/api/v1"):
            continue
        for method, operation in methods.items():
            if method not in {"get", "post", "put", "delete", "patch"}:
                continue
            responses = operation["responses"]
            if method == "post" and path == "/api/v1/auth/logout":
                assert "204" in responses and "content" not in responses["204"]
            else:
                success_codes = [
                    code for code in responses if code.startswith("2")
                ]
                assert len(success_codes) == 1, (method, path, success_codes)
                schema = responses[success_codes[0]]["content"]["application/json"]["schema"]
                ref = schema["$ref"].split("/")[-1]
                assert ref.startswith("ApiResponse_") or ref.startswith("Page_"), (
                    method,
                    path,
                    ref,
                )
                resolved = schemas[ref]
                assert set(resolved["properties"]) == SUCCESS_KEYS
                assert "data" in resolved["required"]
            for status_code in ("401", "403", "404", "422"):
                assert status_code in responses
                ref = responses[status_code]["content"]["application/json"]["schema"]["$ref"]
                assert ref == "#/components/schemas/ErrorResponse"


def test_pagination_meta_external_field_names_and_empty_values():
    assert PaginationMeta(page=1, limit=20, totalItems=0, totalPages=0).model_dump() == {
        "page": 1,
        "limit": 20,
        "totalItems": 0,
        "totalPages": 0,
    }
    assert COMMON_ERROR_RESPONSES[500]["model"].__name__ == "ErrorResponse"


def test_object_list_paginated_and_empty_success_responses(phase2_env):
    client, _, supervisor, _, _ = phase2_env
    headers = _auth_headers(client)

    # Object response
    me = client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    body = me.json()
    _assert_success(body)
    assert body["data"]["id"] == supervisor.id

    # Non-paginated list response (non-empty)
    stages = client.get("/api/v1/monitoring/pipeline-stages", headers=headers)
    assert stages.status_code == 200
    body = stages.json()
    _assert_success(body)
    assert isinstance(body["data"], list) and len(body["data"]) == 12

    # Non-paginated empty list response
    logs = client.get("/api/v1/monitoring/activity-logs", headers=headers)
    assert logs.status_code == 200
    body = logs.json()
    _assert_success(body)
    assert body["data"] == []

    # Paginated response
    users = client.get("/api/v1/users?page=1&page_size=1", headers=headers)
    assert users.status_code == 200
    body = users.json()
    _assert_success(body, paginated=True)
    assert isinstance(body["data"], list) and len(body["data"]) == 1
    assert body["meta"] == {
        "page": 1,
        "limit": 1,
        "totalItems": 2,
        "totalPages": 2,
    }

    # Paginated empty list response
    empty = client.get("/api/v1/users?search=does-not-exist", headers=headers)
    assert empty.status_code == 200
    body = empty.json()
    _assert_success(body, paginated=True)
    assert body["data"] == []
    assert body["meta"] == {
        "page": 1,
        "limit": 20,
        "totalItems": 0,
        "totalPages": 0,
    }


def test_error_contract_status_details_and_headers(env):
    client, _, _ = env

    _assert_error(client.get("/api/v1/auth/me"), 401, "UNAUTHORIZED")
    unauthorized = client.get("/api/v1/auth/me")
    assert unauthorized.headers.get("WWW-Authenticate") == "Bearer"

    _assert_error(
        client.get("/api/v1/no-such-endpoint"),
        404,
        "NOT_FOUND",
        "Not Found",
    )
    _assert_error(
        client.get("/api/v1/auth/login"),
        405,
        "METHOD_NOT_ALLOWED",
    )

    bad_query = client.get("/api/v1/users?page=0", headers=_auth_headers(client))
    body = _assert_error(bad_query, 422, "VALIDATION_ERROR", "Request validation failed.")
    assert body["error"]["details"] and all(
        set(detail) == {"field", "message", "type"}
        for detail in body["error"]["details"]
    )

    bad_login = client.post("/api/v1/auth/login", json={})
    body = _assert_error(bad_login, 422, "VALIDATION_ERROR", "Invalid login payload.")
    assert body["error"]["details"] and all(
        set(detail) == {"field", "message", "type"}
        for detail in body["error"]["details"]
    )

    headers = _auth_headers(client)
    invalid_setting = client.put(
        "/api/v1/settings/unknown_key", json={"value": 1}, headers=headers
    )
    body = _assert_error(invalid_setting, 422, "VALIDATION_ERROR")
    assert body["error"]["details"] == [{"known_keys": [
        "business_timezone", "qc_score_threshold", "week_start_day"
    ]}]
    assert invalid_setting.headers.get("X-Request-ID") == body["error"]["request_id"]


def test_conflict_and_not_found_error_details_are_normalized(selection_env):
    client, _, _ = selection_env
    auth = _auth_headers(client)
    headers = {"X-API-Key": settings.API_KEY}
    payload = {
        "agent_id": 2,
        "ticket_id": 1,
        "storage_uri": "supabase://calls-audio/day1-1.aac",
        "audio_format": "aac",
        "duration_seconds": 300,
        "started_at": "2026-12-27T09:00:00Z",
    }
    conflict = client.post("/api/v1/calls", json=payload, headers=headers)
    body = _assert_error(conflict, 409, "DUPLICATE_STORAGE_URI")
    assert body["error"]["details"] == []

    missing = client.get("/api/v1/calls/999999", headers=auth)
    body = _assert_error(missing, 404, "CALL_NOT_FOUND")
    assert body["message"] == "Call 999999 does not exist."
    assert body["error"]["details"] == []


class AppExceptionStub:
    def __init__(self, error):
        self.error = error

    async def handler(self, request: Request):
        raise self.error


@pytest.mark.parametrize(
    "error,status_code,code",
    [
        (UnauthorizedError("nope"), 401, "UNAUTHORIZED"),
        (NotFoundError("gone", details="single"), 404, "NOT_FOUND"),
        (ConflictError("clash", details={"a": 1}), 409, "CONFLICT"),
    ],
)
def test_app_error_details_normalization_and_required_headers(env, error, status_code, code):
    client, _, _ = env
    stub = AppExceptionStub(error)
    app.add_api_route("/api/v1/_contract-error", stub.handler, methods=["GET"])
    try:
        response = client.get("/api/v1/_contract-error")
        body = _assert_error(response, status_code, code, error.message)
        assert body["error"]["details"] == error.details
        if status_code == 401:
            assert response.headers.get("WWW-Authenticate") == "Bearer"
    finally:
        app.router.routes.pop()


def test_unhandled_500_error_is_safe_and_uses_error_contract(env):
    client, _, _ = env

    async def boom(request: Request):
        raise RuntimeError("secret internal details")

    app.add_api_route("/api/v1/_contract-500", boom, methods=["GET"])
    try:
        response = client.get("/api/v1/_contract-500")
        body = _assert_error(response, 500, "INTERNAL_ERROR", "An unexpected error occurred.")
        assert body["error"]["details"] == []
        assert "secret" not in response.text
    finally:
        app.router.routes.pop()


def test_logout_204_exception_and_root_health_exclusions(env):
    client, _, _ = env
    headers = _auth_headers(client)
    logout = client.post("/api/v1/auth/logout", headers=headers)
    assert logout.status_code == 204
    assert logout.content == b""

    root = client.get("/")
    assert root.status_code == 200
    assert "success" not in root.json()

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json() == {"status": "ok"}
