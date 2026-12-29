from sqlalchemy.orm import Session

from app.api.deps import Pagination
from app.core.errors import NotFoundError, ValidationError
from app.repositories.user_repository import UserRepository
from app.schemas.common import Page
from app.schemas.user import UserRead

SORTABLE_FIELDS = {"full_name", "-full_name", "email", "-email", "id", "-id"}


class UserService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.users = UserRepository(db)

    def list_users(
        self,
        *,
        role: str | None,
        is_active: bool | None,
        search: str | None,
        sort: str | None,
        pagination: Pagination,
    ) -> Page[UserRead]:
        if sort is not None and sort not in SORTABLE_FIELDS:
            raise ValidationError(
                f"Unsupported sort field: {sort}",
                details={"sort": sorted(SORTABLE_FIELDS)},
            )
        items, total = self.users.list(
            role=role,
            is_active=is_active,
            search=search,
            sort=sort,
            offset=pagination.offset,
            limit=pagination.limit,
        )
        return Page.create(
            [UserRead.model_validate(u) for u in items],
            total,
            pagination.page,
            pagination.page_size,
        )

    def get_user(self, user_id: int) -> UserRead:
        user = self.users.get(user_id)
        if user is None:
            raise NotFoundError(f"User {user_id} does not exist.", code="USER_NOT_FOUND")
        return UserRead.model_validate(user)
