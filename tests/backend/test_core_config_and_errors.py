from datetime import datetime, date, time, timezone
from zoneinfo import ZoneInfo

import pytest
from pydantic import ValidationError as PydanticValidationError

from app.core.config import Settings, settings
from app.core.errors import AppError
from app.core.time import (
    get_business_date,
    get_business_tz,
    latest_closed_shift_date,
    local_time_of,
    shift_window_end,
    to_business_tz,
)
from app.integrations.storage import get_audio_storage
from app.integrations.storage.base import AudioStorage
from app.main import app
from app.repositories.call_repository import CallRepository


BASE_SETTINGS = {
    "DATABASE_URL": "postgresql+psycopg://u:p@localhost:5432/db",
    "SUPABASE_URL": "https://test-project.supabase.co",
    "SUPABASE_SERVICE_ROLE_KEY": "test-service-role-key",
    "SUPABASE_STORAGE_BUCKET": "calls-audio",
}
STRONG_SECRET = "a-very-long-random-secret-value-1234567890"


class _Storage(AudioStorage):
    def exists(self, storage_uri: str) -> bool:
        return True

    def get_playback_url(self, storage_uri: str, expires_in: int) -> str:
        self.expires_in = expires_in
        return "https://example.supabase.co/storage/v1/object/sign/calls-audio/x.aac?token=t"


def _login_headers(client):
    token = client.post(
        "/api/v1/auth/login",
        json={"email": "supervisor@test.com", "password": "sup-secret"},
    ).json()["data"]["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_signed_url_expiry_and_env_alias(monkeypatch):
    # app.main.load_dotenv() may load backend/.env into os.environ; isolate secrets.
    for key in ("JWT_SECRET_KEY", "API_KEY", "APP_ENV", "ENVIRONMENT"):
        monkeypatch.delenv(key, raising=False)
    assert settings.SUPABASE_SIGNED_URL_EXPIRES == 300

    # APP_ENV is the variable actually used in .env / .env.example / README.
    dev = Settings(_env_file=None, APP_ENV="development", **BASE_SETTINGS)
    assert dev.ENVIRONMENT == "development"

    prod = Settings(
        _env_file=None,
        APP_ENV="production",
        JWT_SECRET_KEY=STRONG_SECRET,
        API_KEY=STRONG_SECRET,
        **BASE_SETTINGS,
    )
    assert prod.ENVIRONMENT == "production"
    assert Settings(
        _env_file=None,
        ENVIRONMENT="production",
        JWT_SECRET_KEY=STRONG_SECRET,
        API_KEY=STRONG_SECRET,
        **BASE_SETTINGS,
    ).ENVIRONMENT == "production"

    with pytest.raises(PydanticValidationError, match="JWT_SECRET_KEY"):
        Settings(_env_file=None, APP_ENV="production", **BASE_SETTINGS)
    with pytest.raises(PydanticValidationError, match="API_KEY"):
        Settings(
            _env_file=None,
            APP_ENV="staging",
            JWT_SECRET_KEY=STRONG_SECRET,
            **BASE_SETTINGS,
        )
    with pytest.raises(PydanticValidationError, match="API_KEY"):
        Settings(
            _env_file=None,
            APP_ENV="production",
            JWT_SECRET_KEY=STRONG_SECRET,
            API_KEY="too-short",
            **BASE_SETTINGS,
        )


def test_time_utilities_accept_optional_tz_name():
    moment = datetime(2026, 12, 27, 22, 30, tzinfo=timezone.utc)
    assert get_business_tz() == ZoneInfo("Africa/Cairo")
    assert get_business_tz("Europe/London") == ZoneInfo("Europe/London")

    assert get_business_date(moment) == date(2026, 12, 28)
    assert get_business_date(moment, "Europe/London") == date(2026, 12, 27)
    assert local_time_of(moment) == time(0, 30)
    assert local_time_of(moment, "Europe/London") == time(22, 30)
    assert to_business_tz(moment, "Europe/London").hour == 22

    assert shift_window_end(date(2026, 12, 27), time(16, 0), time(0, 0)) == datetime(
        2026, 12, 27, 22, 0, tzinfo=timezone.utc
    )
    assert latest_closed_shift_date(time(16, 0), time(0, 0), moment) == date(2026, 12, 27)


def test_error_details_always_serialized_as_list(env):
    client, _, _ = env
    assert AppError().details == []
    assert AppError(details={"key": "x"}).details == [{"key": "x"}]
    assert AppError(details="oops").details == ["oops"]
    assert AppError(details=("a", "b")).details == ["a", "b"]

    not_found = client.get("/api/v1/no-such-endpoint")
    assert not_found.status_code == 404
    assert not_found.json()["error"]["details"] == []

    headers = _login_headers(client)
    invalid_setting = client.put(
        "/api/v1/settings/unknown_key", json={"value": 1}, headers=headers
    )
    assert invalid_setting.status_code == 422
    details = invalid_setting.json()["error"]["details"]
    assert isinstance(details, list) and isinstance(details[0], dict)

    bad_login = client.post("/api/v1/auth/login", json={})
    assert bad_login.status_code == 422
    assert isinstance(bad_login.json()["error"]["details"], list)


def test_business_timezone_setting_affects_call_business_date_immediately(selection_env):
    client, db, agent = selection_env
    headers = _login_headers(client)
    storage = _Storage()
    app.dependency_overrides[get_audio_storage] = lambda: storage
    try:
        # 22:30 UTC = 00:30 Cairo (Dec 28, Shift 3), but 22:30 London (Dec 27, Shift 2).
        payload = {
            "agent_id": agent.id,
            "ticket_id": 1,
            "storage_uri": "supabase://calls-audio/tz-cairo.aac",
            "audio_format": "aac",
            "duration_seconds": 300,
            "started_at": "2026-12-27T22:30:00Z",
        }
        cairo = client.post("/api/v1/calls", json=payload, headers={"X-API-Key": settings.API_KEY})
        assert cairo.status_code == 201, cairo.text
        assert cairo.json()["success"] is True and cairo.json()["meta"] is None
        assert cairo.json()["data"]["business_date"] == "2026-12-28"
        assert cairo.json()["data"]["shift"]["id"] == 3

        audio = client.get(f"/api/v1/calls/{cairo.json()['data']['id']}/audio", headers=headers)
        assert audio.status_code == 200
        assert audio.json()["success"] is True and audio.json()["meta"] is None
        assert storage.expires_in == settings.SUPABASE_SIGNED_URL_EXPIRES == 300

        changed = client.put(
            "/api/v1/settings/business_timezone",
            json={"value": "Europe/London"},
            headers=headers,
        )
        assert changed.status_code == 200
        assert changed.json()["data"]["business_timezone"] == "Europe/London"

        payload["storage_uri"] = "supabase://calls-audio/tz-london.aac"
        london = client.post("/api/v1/calls", json=payload, headers={"X-API-Key": settings.API_KEY})
        assert london.status_code == 201, london.text
        assert london.json()["data"]["business_date"] == "2026-12-27"
        assert london.json()["data"]["shift"]["id"] == 2
    finally:
        app.dependency_overrides.pop(get_audio_storage, None)


def test_call_registration_contract_error_codes(selection_env, monkeypatch):
    client, _, agent = selection_env
    headers_key = {"X-API-Key": settings.API_KEY}
    base = {
        "agent_id": agent.id,
        "ticket_id": 1,
        "storage_uri": "supabase://calls-audio/new-call.aac",
        "audio_format": "aac",
        "duration_seconds": 300,
        "started_at": "2026-12-27T09:00:00Z",
    }
    app.dependency_overrides[get_audio_storage] = lambda: _Storage()
    try:
        # Duplicate storage_uri -> 409 DUPLICATE_STORAGE_URI.
        duplicate = client.post(
            "/api/v1/calls",
            json={**base, "storage_uri": "supabase://calls-audio/day1-1.aac"},
            headers=headers_key,
        )
        assert duplicate.status_code == 409
        assert duplicate.json()["error"]["code"] == "DUPLICATE_STORAGE_URI"
        assert isinstance(duplicate.json()["error"]["details"], list)

        # Supervisor id passed as agent -> 422 USER_NOT_AN_AGENT.
        token = client.post(
            "/api/v1/auth/login",
            json={"email": "supervisor@test.com", "password": "sup-secret"},
        ).json()["data"]["access_token"]
        sup_id = client.get(
            "/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}
        ).json()["data"]["id"]
        bad_agent = client.post(
            "/api/v1/calls", json={**base, "agent_id": sup_id}, headers=headers_key
        )
        assert bad_agent.status_code == 422
        assert bad_agent.json()["error"]["code"] == "USER_NOT_AN_AGENT"

        # No shift covering the call -> 422 CALL_OUTSIDE_SHIFT.
        monkeypatch.setattr(
            CallRepository, "find_shift_containing", lambda self, moment, tz_name=None: None
        )
        outside = client.post("/api/v1/calls", json=base, headers=headers_key)
        assert outside.status_code == 422
        assert outside.json()["error"]["code"] == "CALL_OUTSIDE_SHIFT"
    finally:
        app.dependency_overrides.pop(get_audio_storage, None)
