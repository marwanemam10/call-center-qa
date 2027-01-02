def _supervisor_headers(client):
    token = client.post(
        "/api/v1/auth/login",
        json={"email": "supervisor@test.com", "password": "sup-secret"},
    ).json()["data"]["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_selection_run_creation_endpoint_is_not_exposed(selection_env):
    client, _, _ = selection_env
    response = client.post(
        "/api/v1/selection-runs",
        json={"shift_id": 1, "business_date": "2026-12-27", "seed": 7},
        headers=_supervisor_headers(client),
    )
    assert response.status_code == 405


def test_list_selection_runs_supports_shift_and_business_date_filters(selection_env):
    from app.services.selection_service import SelectionService
    from tests.backend.conftest import SELECTION_DAY_1, SELECTION_DAY_2

    client, db, _ = selection_env
    service = SelectionService(db)
    service.run_for_shift(shift_id=1, business_date=SELECTION_DAY_1, seed=7)
    service.run_for_shift(shift_id=1, business_date=SELECTION_DAY_2, seed=9)

    headers = _supervisor_headers(client)
    response = client.get("/api/v1/selection-runs?shift_id=1", headers=headers)

    assert response.status_code == 200
    payload = response.json()
    assert payload["meta"]["totalItems"] == 2
    assert {item["business_date"] for item in payload["data"]} == {
        str(SELECTION_DAY_1),
        str(SELECTION_DAY_2),
    }

    filtered = client.get(
        f"/api/v1/selection-runs?shift_id=1&business_date={SELECTION_DAY_2}",
        headers=headers,
    )
    assert filtered.status_code == 200
    assert filtered.json()["meta"]["totalItems"] == 1
    assert filtered.json()["data"][0]["business_date"] == str(SELECTION_DAY_2)


def test_list_selection_runs_supports_date_range_and_status_filters(selection_env):
    from app.services.selection_service import SelectionService
    from tests.backend.conftest import SELECTION_DAY_1, SELECTION_DAY_2

    client, db, _ = selection_env
    service = SelectionService(db)
    service.run_for_shift(shift_id=1, business_date=SELECTION_DAY_1, seed=7)
    service.run_for_shift(shift_id=1, business_date=SELECTION_DAY_2, seed=9)
    headers = _supervisor_headers(client)

    response = client.get(
        "/api/v1/selection-runs?date_from=2026-12-28&date_to=2026-12-28&status=completed",
        headers=headers,
    )
    assert response.status_code == 200
    assert response.json()["meta"]["totalItems"] == 1
    assert response.json()["data"][0]["business_date"] == str(SELECTION_DAY_2)


def test_list_selection_runs_rejects_unknown_status(selection_env):
    client, _, _ = selection_env
    response = client.get(
        "/api/v1/selection-runs?status=unknown",
        headers=_supervisor_headers(client),
    )
    assert response.status_code == 422


def test_list_selections_returns_nested_call_and_agent_data(selection_env):
    from app.services.selection_service import SelectionService
    from tests.backend.conftest import SELECTION_DAY_1

    client, db, agent = selection_env
    run = SelectionService(db).run_for_shift(
        shift_id=1, business_date=SELECTION_DAY_1, seed=7
    )
    headers = _supervisor_headers(client)

    response = client.get(
        f"/api/v1/selections?selection_run_id={run.id}", headers=headers
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["meta"]["totalItems"] == 2
    assert len(payload["data"]) == 2

    first = payload["data"][0]
    assert first["selection_run_id"] == run.id
    assert first["call_id"] in {1, 2}
    assert first["call"]["id"] == first["call_id"]
    assert first["call"]["call_code"] == f"CALL-{first['call_id']}"
    assert first["call"]["duration_seconds"] in {300, 420}
    assert first["agent"]["id"] == agent.id
    assert first["agent"]["full_name"] == "Agent One"


def test_list_selections_unknown_selection_run_returns_empty_page(selection_env):
    client, _, _ = selection_env
    response = client.get(
        "/api/v1/selections?selection_run_id=999999",
        headers=_supervisor_headers(client),
    )

    assert response.status_code == 200
    assert response.json()["meta"]["totalItems"] == 0
    assert response.json()["data"] == []


def test_get_selection_run_returns_404_for_unknown_id(selection_env):
    client, _, _ = selection_env
    response = client.get(
        "/api/v1/selection-runs/999999",
        headers=_supervisor_headers(client),
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "SELECTION_RUN_NOT_FOUND"
