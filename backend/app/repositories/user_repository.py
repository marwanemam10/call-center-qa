import re
from collections.abc import Sequence

from sqlalchemy import String, func, select, update
from sqlalchemy.orm import Session

from app.core.time import utc_now
from app.models.user import RefreshToken, User

_EMPLOYEE_CODE_RE = re.compile(r"^EMP-(\d+)$", re.IGNORECASE)


def parse_employee_code(value: str) -> int | None:
    """Return the numeric id encoded in `EMP-<id>`, or None for other strings."""
    match = _EMPLOYEE_CODE_RE.match(value.strip())
    return int(match.group(1)) if match else None


class UserRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get(self, user_id: int) -> User | None:
        return self.db.get(User, user_id)

    def get_by_email(self, email: str) -> User | None:
        return self.db.scalars(select(User).where(User.email == email)).first()

    def list(
        self,
        *,
        role: str | None,
        is_active: bool | None,
        search: str | None,
        sort: str | None,
        offset: int,
        limit: int,
    ) -> tuple[Sequence[User], int]:
        stmt = select(User)
        if role is not None:
            stmt = stmt.where(User.role == role)
        if is_active is not None:
            stmt = stmt.where(User.is_active.is_(is_active))
        if search:
            term = search.strip()
            employee_id = parse_employee_code(term)
            if employee_id is not None:
                stmt = stmt.where(User.id == employee_id)
            else:
                pattern = f"%{term}%"
                stmt = stmt.where(
                    User.full_name.ilike(pattern)
                    | User.email.ilike(pattern)
                    | User.id.cast(String).ilike(pattern)
                )

        sort_columns = {
            "full_name": User.full_name.asc(),
            "-full_name": User.full_name.desc(),
            "email": User.email.asc(),
            "-email": User.email.desc(),
            "id": User.id.asc(),
            "-id": User.id.desc(),
        }
        stmt = stmt.order_by(sort_columns.get(sort or "full_name", User.full_name.asc()), User.id.asc())

        total = self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        items = self.db.scalars(stmt.offset(offset).limit(limit)).all()
        return items, total

    def get_refresh_token(self, token_hash: str) -> RefreshToken | None:
        return self.db.scalars(
            select(RefreshToken).where(RefreshToken.token_hash == token_hash)
        ).first()

    def add_refresh_token(self, token: RefreshToken) -> None:
        self.db.add(token)

    def revoke_all_refresh_tokens(self, user_id: int) -> bool:
        """Revoke every active refresh token for `user_id`; return whether any changed."""
        result = self.db.execute(
            update(RefreshToken)
            .where(
                RefreshToken.user_id == user_id,
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=utc_now())
        )
        return (result.rowcount or 0) > 0
