"""Supabase Storage backend for call recordings (private bucket + signed URLs).

Database `storage_uri` format: "supabase://<bucket>/<object_key>"
(e.g. "supabase://calls-audio/call-1.aac"). "s3://<bucket>/<object_key>" is also accepted.
"""

import ssl
from urllib.parse import quote, urlsplit

import certifi
import httpx

from app.core.errors import NotFoundError, ServiceUnavailableError
from app.integrations.storage.base import AudioStorage

SCHEMES = ("supabase://", "s3://")
BUCKET_SCHEME = "supabase://"


def _ssl_context() -> ssl.SSLContext:
    """Trust the operating system's certificates as well as certifi's.

    httpx uses certifi alone, which fails on machines where an antivirus or a corporate
    proxy re-signs HTTPS traffic with a root installed only in the system store.
    """
    context = ssl.create_default_context()
    context.load_verify_locations(cafile=certifi.where())
    return context


class SupabaseAudioStorage(AudioStorage):
    def __init__(
        self,
        *,
        supabase_url: str,
        service_role_key: str,
        bucket: str,
        timeout: float = 15.0,
        client: httpx.Client | None = None,
    ) -> None:
        base = supabase_url.strip().rstrip("/")
        for suffix in ("/rest/v1", "/storage/v1", "/auth/v1"):
            if base.endswith(suffix):
                base = base[: -len(suffix)]
                break
        self.base_url = base.rstrip("/")
        self.bucket = bucket.strip("/")
        self._client = client or httpx.Client(timeout=timeout, verify=_ssl_context())
        self._headers = {"apikey": service_role_key}
        # Legacy service_role keys are JWTs and use Bearer too; new sb_secret_* keys
        # are not JWTs and must only be sent via the `apikey` header.
        if not service_role_key.startswith("sb_"):
            self._headers["Authorization"] = f"Bearer {service_role_key}"

    def _object_key(self, storage_uri: str) -> str | None:
        """Extract `<object_key>` from `supabase://<bucket>/<object_key>` (or `s3://...`)."""
        if not storage_uri or not storage_uri.startswith(SCHEMES):
            return None
        parsed = urlsplit(storage_uri)
        if parsed.netloc != self.bucket:
            return None
        key = parsed.path.lstrip("/")
        return key or None

    def _check_response(self, resp: httpx.Response, *, uri: str) -> bool:
        """Return True for success, False for missing object/prefix, raise on auth/server errors."""
        if resp.status_code < 400:
            return True
        if resp.status_code in (401, 403):
            raise ServiceUnavailableError(
                "Supabase Storage rejected the configured credentials or bucket permissions.",
                code="STORAGE_AUTH_ERROR",
            )
        if resp.status_code in (400, 404):
            return False
        raise ServiceUnavailableError(
            f"Supabase Storage request failed (HTTP {resp.status_code}).",
            code="STORAGE_UNAVAILABLE",
            details={"storage_uri": uri},
        )

    def exists(self, storage_uri: str) -> bool:
        key = self._object_key(storage_uri)
        if key is None:
            return False

        folder, _, filename = key.rpartition("/")
        endpoint = f"{self.base_url}/storage/v1/object/list/{self.bucket}"
        try:
            resp = self._client.post(
                endpoint,
                headers={**self._headers, "Content-Type": "application/json"},
                json={"prefix": folder, "limit": 100, "offset": 0, "search": filename},
            )
        except httpx.HTTPError as exc:
            raise ServiceUnavailableError(
                "Could not reach Supabase Storage.",
                code="STORAGE_UNAVAILABLE",
            ) from exc

        if not self._check_response(resp, uri=storage_uri):
            return False

        items = resp.json()
        if not isinstance(items, list):
            return False
        return any(isinstance(item, dict) and item.get("name") == filename for item in items)

    def get_playback_url(self, storage_uri: str, expires_in: int) -> str:
        key = self._object_key(storage_uri)
        if key is None:
            raise NotFoundError(
                "Recording reference is not valid for the configured Supabase bucket.",
                code="AUDIO_NOT_FOUND",
            )

        endpoint = f"{self.base_url}/storage/v1/object/sign/{self.bucket}/{quote(key, safe='/')}"
        try:
            resp = self._client.post(
                endpoint,
                headers={**self._headers, "Content-Type": "application/json"},
                json={"expiresIn": expires_in},
            )
        except httpx.HTTPError as exc:
            raise ServiceUnavailableError(
                "Could not reach Supabase Storage.",
                code="STORAGE_UNAVAILABLE",
            ) from exc

        if resp.status_code in (400, 404):
            raise NotFoundError(
                "Recording was not found in Supabase Storage.",
                code="AUDIO_NOT_FOUND",
            )
        self._check_response(resp, uri=storage_uri)

        signed = resp.json().get("signedURL") or ""
        if not signed:
            raise ServiceUnavailableError(
                "Supabase Storage did not return a signed URL.",
                code="STORAGE_UNAVAILABLE",
            )
        if signed.startswith(("http://", "https://")):
            return signed
        # Supabase versions return either "/object/sign/..." or "/storage/v1/object/sign/...".
        path = signed.removeprefix("/storage/v1")
        if not path.startswith("/"):
            path = "/" + path
        return f"{self.base_url}/storage/v1{path}"

    def check_availability(self, *, timeout: float = 2.0) -> bool:
        """Lightweight readiness check for the configured Supabase Storage project/bucket.

        Issues a single GET on the bucket metadata endpoint: no uploads, downloads or
        object listing.
        """
        endpoint = f"{self.base_url}/storage/v1/bucket/{quote(self.bucket, safe='')}"
        try:
            resp = self._client.get(endpoint, headers=self._headers, timeout=timeout)
        except httpx.HTTPError as exc:
            raise ServiceUnavailableError(
                "Could not reach Supabase Storage.",
                code="STORAGE_UNAVAILABLE",
            ) from exc
        if resp.status_code >= 400:
            raise ServiceUnavailableError(
                f"Supabase Storage bucket is unavailable (HTTP {resp.status_code}).",
                code="STORAGE_UNAVAILABLE",
                details={"bucket": self.bucket},
            )
        return True

    def list_objects(self, prefix: str = "", *, limit: int = 100, offset: int = 0) -> list[dict]:
        """List objects in a folder prefix (helper for scripts/seeders, not part of AudioStorage)."""
        endpoint = f"{self.base_url}/storage/v1/object/list/{self.bucket}"
        try:
            resp = self._client.post(
                endpoint,
                headers={**self._headers, "Content-Type": "application/json"},
                json={"prefix": prefix, "limit": limit, "offset": offset},
            )
        except httpx.HTTPError as exc:
            raise ServiceUnavailableError(
                "Could not reach Supabase Storage.",
                code="STORAGE_UNAVAILABLE",
            ) from exc
        self._check_response(resp, uri=f"{BUCKET_SCHEME}{self.bucket}/{prefix}")
        data = resp.json()
        return data if isinstance(data, list) else []
