from urllib.parse import parse_qs

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_supervisor
from app.core.errors import ValidationError
from app.schemas.auth import LoginRequest, MeRead, RefreshRequest, TokenPair
from app.schemas.common import COMMON_ERROR_RESPONSES
from app.services.auth_service import AuthService

router = APIRouter(
    prefix="/auth",
    tags=["auth"],
    responses=COMMON_ERROR_RESPONSES,
)


def get_auth_service(db: Session = Depends(get_db)) -> AuthService:
    return AuthService(db)


@router.post(
    "/login",
    response_model=TokenPair,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "application/json": {
                    "schema": LoginRequest.model_json_schema(),
                    "example": {
                        "email": "ehsansamy9@gmail.com",
                        "password": "your-password",
                    },
                },
                "application/x-www-form-urlencoded": {
                    "schema": {
                        "type": "object",
                        "required": ["username", "password"],
                        "properties": {
                            "username": {
                                "type": "string",
                                "description": "User email (OAuth2 username field)",
                            },
                            "password": {"type": "string"},
                            "grant_type": {"type": "string", "default": "password"},
                        },
                    }
                },
            },
        }
    },
)
async def login(
    request: Request,
    service: AuthService = Depends(get_auth_service),
):
    """Authenticate with email and password; returns an access + refresh token pair.

    Accepts OAuth2 password-flow form data (`username` = email, `password`) for Swagger's
    Authorize button, or JSON `{email, password}` for direct API clients.
    """
    content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if content_type == "application/json":
        payload = LoginRequest.model_validate(await request.json())
    elif content_type == "application/x-www-form-urlencoded":
        # Parse urlencoded directly (Swagger OAuth2 Authorize flow); no multipart parser needed.
        form = parse_qs((await request.body()).decode("utf-8"))
        username = (form.get("username") or form.get("email") or [None])[-1]
        password = (form.get("password") or [None])[-1]
        if not username or not password:
            raise ValidationError(
                "username (email) and password are required.",
                details={"fields": ["username", "password"]},
            )
        payload = LoginRequest(email=username, password=password)
    else:
        form = await request.form()
        username = form.get("username") or form.get("email")
        password = form.get("password")
        if not isinstance(username, str) or not isinstance(password, str) or not username or not password:
            raise ValidationError(
                "username (email) and password are required.",
                details={"fields": ["username", "password"]},
            )
        payload = LoginRequest(email=username, password=password)

    return service.login(payload)


@router.post("/refresh", response_model=TokenPair)
def refresh(
    payload: RefreshRequest,
    service: AuthService = Depends(get_auth_service),
):
    """Exchange a refresh token for a new pair; the old refresh token is revoked."""
    return service.refresh(payload)


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=COMMON_ERROR_RESPONSES,
)
def logout(
    payload: RefreshRequest,
    user=Depends(require_supervisor),
    service: AuthService = Depends(get_auth_service),
):
    """Revoke the current user's refresh token."""
    service.logout(payload, user)


@router.get("/me", response_model=MeRead, responses=COMMON_ERROR_RESPONSES)
def me(user=Depends(require_supervisor), service: AuthService = Depends(get_auth_service)):
    return service.me(user)
