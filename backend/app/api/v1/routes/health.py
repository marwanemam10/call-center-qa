from fastapi import APIRouter, Depends, Request
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exception_handlers import _error_response
from app.db.session import get_db
from app.integrations.storage import get_audio_storage

router = APIRouter(prefix="/health", tags=["health"])

_READINESS_TIMEOUT = 2.0
_REDIS_CONNECT_TIMEOUT = 1.0


@router.get("")
def health_check() -> dict[str, str]:
    """Pure liveness probe: no database, Redis or storage queries."""
    return {"status": "ok"}


def _check_database(db: Session) -> str:
    try:
        db.execute(text("SELECT 1").execution_options(timeout=_READINESS_TIMEOUT))
        return "ok"
    except Exception:
        db.rollback()
        return "error"


def _check_redis() -> str:
    redis_url = (settings.REDIS_URL or "").strip()
    if not redis_url:
        return "disabled"
    try:
        import redis

        client = redis.from_url(
            redis_url,
            socket_connect_timeout=_REDIS_CONNECT_TIMEOUT,
            socket_timeout=_REDIS_CONNECT_TIMEOUT,
        )
        client.ping()
        return "ok"
    except Exception:
        return "error"


def _check_storage() -> str:
    try:
        check = getattr(get_audio_storage(), "check_availability", None)
        if check is None:
            return "skipped"
        check(timeout=_READINESS_TIMEOUT)
        return "ok"
    except Exception:
        return "error"


@router.get("/ready")
def readiness_check(request: Request, db: Session = Depends(get_db)):
    """Readiness probe for required dependencies (Redis only when configured)."""
    checks = {
        "database": _check_database(db),
        "redis": _check_redis(),
        "storage": _check_storage(),
    }
    if all(status in ("ok", "disabled", "skipped") for status in checks.values()):
        return {"status": "ready", "checks": checks}
    return _error_response(
        request,
        503,
        "SERVICE_UNAVAILABLE",
        "A required service is unavailable.",
        details={"checks": checks},
        extra={"checks": checks},
    )
