from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.user import RoleLiteral


class LoginRequest(BaseModel):
    email: str = Field(min_length=1, max_length=255)
    password: str = Field(min_length=1)

    @field_validator("email")
    @classmethod
    def _normalized_email(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("email must not be blank")
        return normalized

    @field_validator("password")
    @classmethod
    def _non_blank_password(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("password must not be blank")
        return value


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=1)


class LogoutRequest(BaseModel):
    refresh_token: str | None = Field(default=None, min_length=1)


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class MeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    email: str
    role: RoleLiteral
