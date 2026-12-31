from datetime import timedelta, timezone

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import ForbiddenError, UnauthorizedError
from app.core.security import (
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.core.time import utc_now
from app.models.user import RefreshToken, User
from app.repositories.user_repository import UserRepository
from app.schemas.auth import LoginRequest, MeRead, RefreshRequest, TokenPair


def _as_utc(value):
    """Timestamptz comes back aware from PostgreSQL, naive from SQLite."""
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


class AuthService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.users = UserRepository(db)

    def _issue_pair(self, user: User) -> TokenPair:
        refresh_token = generate_refresh_token()
        self.users.add_refresh_token(
            RefreshToken(
                user_id=user.id,
                token_hash=hash_token(refresh_token),
                expires_at=utc_now() + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
            )
        )
        return TokenPair(
            access_token=create_access_token(user.id),
            refresh_token=refresh_token,
            token_type="bearer",
        )

    def login(self, payload: LoginRequest) -> TokenPair:
        user = self.users.get_by_email(payload.email)
        if not verify_password(payload.password, user.password_hash if user else None):
            raise UnauthorizedError("Invalid email or password.")
        if not user.is_active:
            raise ForbiddenError("User account is inactive.")
        if str(getattr(user.role, "value", user.role)) != "supervisor":
            raise ForbiddenError("Supervisor role required.")
        pair = self._issue_pair(user)
        self.db.commit()
        return pair

    def refresh(self, payload: RefreshRequest) -> TokenPair:
        token = self.users.get_refresh_token(hash_token(payload.refresh_token))
        if token is None or token.revoked_at is not None:
            raise UnauthorizedError("Invalid or expired refresh token.")
        if _as_utc(token.expires_at) <= utc_now():
            raise UnauthorizedError("Invalid or expired refresh token.")
        user = self.users.get(token.user_id)
        if user is None or not user.is_active:
            raise ForbiddenError("User not found or inactive.")
        if str(getattr(user.role, "value", user.role)) != "supervisor":
            raise ForbiddenError("Supervisor role required.")

        token.revoked_at = utc_now()
        pair = self._issue_pair(user)
        self.db.commit()
        return pair

    def logout(self, current_user: User, refresh_token: str | None = None) -> None:
        """Revoke one owned refresh token, or all of the current user's tokens if omitted."""
        if refresh_token is None:
            changed = self.users.revoke_all_refresh_tokens(current_user.id)
            if changed:
                self.db.commit()
            return

        token = self.users.get_refresh_token(hash_token(refresh_token))
        if token is None:
            raise UnauthorizedError("Invalid refresh token.")
        if token.user_id != current_user.id:
            raise ForbiddenError("Refresh token does not belong to the current user.")
        if token.revoked_at is None:
            token.revoked_at = utc_now()
            self.db.commit()

    @staticmethod
    def me(user: User) -> MeRead:
        return MeRead.model_validate(user)


__all__ = ["AuthService", "hash_password"]
