from datetime import timedelta
from operator import sub
from types import SimpleNamespace

import httpx
import pytest

from app.core.config import settings
from app.core.errors import NotFoundError, ServiceUnavailableError
from app.core.time import utc_now
from app.integrations.storage.base import AudioStorage
from app.integrations.storage.supabase import SupabaseAudioStorage
from app.main import app
from app.services.call_service import CallService, to_call_read

BASE = "https://example.supabase.co"
BUCKET = "calls-audio"
URI = f"supabase://{BUCKET}/call 1.wav"


def make_client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_supabase_storage_exists_and_signed_url():
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = request.read().decode()
        seen.append((request.method, request.url.path, body, request.headers.get("apikey")))
        if request.url.path.endswith("/object/list/" + BUCKET):
            if "call 1.wav" in body:
                return httpx.Response(200, json=[{"name": "call 1.wav"}])
            return httpx.Response(200, json=[])
        if "/object/sign/" in request.url.path:
            assert '"expiresIn":300' in body.replace(" ", "")
            return httpx.Response(
                200,
                json={
                    "signedURL": f"/object/sign/{BUCKET}/call%201.wav?token=tok123"
                },
            )
        return httpx.Response(404, json={"error": "not found"})

    storage = SupabaseAudioStorage(
        supabase_url=BASE + "/",
        service_role_key="secret-service-key",
        bucket=BUCKET,
        client=make_client(handler),
    )

    assert storage.exists(URI) is True
    # s3:// scheme with the same bucket is also accepted.
    assert storage.exists(f"s3://{BUCKET}/call 1.wav") is True
    assert storage.exists(f"supabase://{BUCKET}/missing.wav") is False
    # Wrong scheme or different bucket is rejected.
    assert storage.exists("local://call 1.wav") is False
    assert storage.exists("supabase://other-bucket/call 1.wav") is False

    url = storage.get_playback_url(URI, 300)
    assert url == f"{BASE}/storage/v1/object/sign/{BUCKET}/call%201.wav?token=tok123"
    assert seen[0][3] == "secret-service-key"

    # New sb_secret_* keys go only in `apikey` (not Authorization: Bearer).
    captured_headers = {}

    def handler_new_key(request: httpx.Request) -> httpx.Response:
        captured_headers.update(dict(request.headers))
        return httpx.Response(200, json=[])

    storage_new = SupabaseAudioStorage(
        supabase_url=BASE,
        service_role_key="sb_secret_abc123",
        bucket=BUCKET,
        client=make_client(handler_new_key),
    )
    storage_new.exists(URI)
    assert captured_headers.get("apikey") == "sb_secret_abc123"
    assert "authorization" not in captured_headers


def test_supabase_storage_normalizes_rest_v1_url():
    seen_urls = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_urls.append(str(request.url))
        return httpx.Response(200, json=[])

    storage = SupabaseAudioStorage(
        supabase_url=f"{BASE}/rest/v1/",
        service_role_key="sb_secret_abc",
        bucket=BUCKET,
        client=make_client(handler),
    )
    storage.exists(f"s3://{BUCKET}/a.wav")
    assert seen_urls == [f"{BASE}/storage/v1/object/list/{BUCKET}"]


def test_supabase_storage_signed_url_with_storage_v1_prefix():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, json={"signedURL": f"/storage/v1/object/sign/{BUCKET}/a.wav?token=xyz"}
        )

    storage = SupabaseAudioStorage(
        supabase_url=BASE,
        service_role_key="key",
        bucket=BUCKET,
        client=make_client(handler),
    )
    assert storage.get_playback_url(f"s3://{BUCKET}/a.wav", 60) == (
        f"{BASE}/storage/v1/object/sign/{BUCKET}/a.wav?token=xyz"
    )


def test_supabase_storage_auth_and_not_found_errors():
    def handler_401(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"message": "Invalid JWT"})

    storage = SupabaseAudioStorage(
        supabase_url=BASE,
        service_role_key="bad-key",
        bucket=BUCKET,
        client=make_client(handler_401),
    )
    with pytest.raises(ServiceUnavailableError) as exc_info:
        storage.exists(URI)
    assert exc_info.value.code == "STORAGE_AUTH_ERROR"

    def handler_404(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"error": "not found"})

    storage_404 = SupabaseAudioStorage(
        supabase_url=BASE,
        service_role_key="key",
        bucket=BUCKET,
        client=make_client(handler_404),
    )
    assert storage_404.exists(URI) is False
    with pytest.raises(NotFoundError) as nf_info:
        storage_404.get_playback_url(URI, 300)
    assert nf_info.value.code == "AUDIO_NOT_FOUND"


class _FakeStorage(AudioStorage):
    def __init__(self, present: bool) -> None:
        self.present = present

    def exists(self, storage_uri: str) -> bool:
        return self.present

    def get_playback_url(self, storage_uri: str, expires_in: int) -> str:
        self.expires_in = expires_in
        return f"{BASE}/storage/v1/object/sign/{BUCKET}/x.wav?token=abc"


def test_audio_endpoint_shape_and_registration_in_openapi():
    paths = app.openapi()["paths"]
    assert "/api/v1/calls/{call_id}/audio" in paths
    assert "/api/v1/calls/{call_id}/audio-url" not in paths

    call = SimpleNamespace(
        id=5,
        storage_uri=URI,
        audio_format="wav",
        duration_seconds=120,
    )
    service = CallService.__new__(CallService)
    service.storage = _FakeStorage(present=True)
    service.calls = SimpleNamespace(get=lambda cid: call)

    before = utc_now()
    res = service.get_audio_url(5)
    after = utc_now()

    assert res.url.endswith("token=abc")
    assert res.audio_format == "wav"
    assert res.duration_seconds == 120
    assert service.storage.expires_in == settings.SUPABASE_SIGNED_URL_EXPIRES == 300
    assert before + timedelta(seconds=300) <= res.expires_at <= after + timedelta(seconds=300)

    service_missing = CallService.__new__(CallService)
    service_missing.storage = _FakeStorage(present=False)
    service_missing.calls = SimpleNamespace(get=lambda cid: call)
    with pytest.raises(NotFoundError) as info:
        service_missing.get_audio_url(5)
    assert info.value.code == "AUDIO_NOT_FOUND"


def test_to_call_read_converts_avg_minutes_to_seconds():
    from datetime import datetime, timezone
    from decimal import Decimal

    now = datetime(2026, 12, 29, 10, 0, tzinfo=timezone.utc)
    sub = SimpleNamespace(
        name="Loan Requirements",
        avg_duration_min=Decimal("5.00"),
        category=SimpleNamespace(name="Loans"),
    )
    call = SimpleNamespace(
        id=1,
        agent=SimpleNamespace(id=2, full_name="Agent A"),
        ticket_id=3,
        shift_id=1,
        duration_seconds=150,
        audio_format="wav",
        started_at=now,
        business_date=now.date(),
        created_at=now,
        ticket=SimpleNamespace(id=3, subcategory=sub, is_complaint=False),
        shift=SimpleNamespace(id=1,name="Morning Shift",),
    )
    read = to_call_read(call)
    assert read.duration_seconds == 150
    assert read.avg_duration_seconds == 300.0
    assert read.duration_ratio == 0.5