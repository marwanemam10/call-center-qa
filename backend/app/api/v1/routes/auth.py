import json
from urllib.parse import parse_qs

from fastapi import APIRouter, Body, Depends, Request, status
from pydantic import ValidationError as PydanticValidationError
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_supervisor
from app.core.errors import ValidationError
from app.schemas.auth import LoginRequest, LogoutRequest, MeRead, RefreshRequest, TokenPair
from app.schemas.common import COMMON_ERROR_RESPONSES, ApiResponse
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
    response_model=ApiResponse[TokenPair],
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
    try:
        if content_type == "application/json" or not content_type:
            raw = await request.body()
            try:
                data = json.loads(raw)
            except (ValueError, UnicodeDecodeError) as exc:
                raise ValidationError("Malformed JSON login payload.") from exc
            if not isinstance(data, dict):
                raise ValidationError("Login payload must be a JSON object.")
            payload = LoginRequest.model_validate(data)
        elif content_type == "application/x-www-form-urlencoded":
            # Parse urlencoded directly (Swagger OAuth2 Authorize flow); no multipart parser needed.
            try:
                form = parse_qs((await request.body()).decode("utf-8"))
            except UnicodeDecodeError as exc:
                raise ValidationError("Malformed form login payload.") from exc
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
    except PydanticValidationError as exc:
        details = [
            {
                "field": ".".join(str(part) for part in err["loc"]),
                "message": err["msg"],
                "type": err["type"],
            }
            for err in exc.errors()
        ]
        raise ValidationError("Invalid login payload.", details=details) from exc

    return ApiResponse(data=service.login(payload))


@router.post("/refresh", response_model=ApiResponse[TokenPair])
def refresh(
    payload: RefreshRequest,
    service: AuthService = Depends(get_auth_service),
):
    """Exchange a refresh token for a new pair; the old refresh token is revoked."""
    return ApiResponse(data=service.refresh(payload))


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        204: {"description": "No content (documented exception: no success envelope body)."},
        **COMMON_ERROR_RESPONSES,
    },
)
def logout(
    payload: LogoutRequest | None = Body(default=None),
    user=Depends(require_supervisor),
    service: AuthService = Depends(get_auth_service),
):
    """Revoke the given refresh token if owned by the current user, or all of their tokens.

    Explicit exception to the /api/v1 success envelope: returns 204 No Content with no response body.
    """
    service.logout(user, payload.refresh_token if payload is not None else None)


@router.get("/me", response_model=ApiResponse[MeRead], responses=COMMON_ERROR_RESPONSES)
def me(user=Depends(require_supervisor), service: AuthService = Depends(get_auth_service)):
    return ApiResponse(data=service.me(user))

# Swagger UI token endpoint
@router.post(
    "/token",
    response_model=TokenPair,
    include_in_schema=False,
)
async def swagger_token(
    request: Request,
    service: AuthService = Depends(get_auth_service),
):
    form = parse_qs((await request.body()).decode("utf-8"))

    username = (form.get("username") or [None])[-1]
    password = (form.get("password") or [None])[-1]

    if not username or not password:
        raise ValidationError(
            "username (email) and password are required."
        )

    payload = LoginRequest(
        email=username,
        password=password,
    )

    return service.login(payload)
