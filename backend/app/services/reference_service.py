from collections.abc import Sequence
from datetime import date, datetime, time, timedelta

from sqlalchemy.orm import Session

from app.api.deps import Pagination
from app.core.errors import ValidationError
from app.core.time import get_business_tz
from app.models.evaluation import KPI
from app.models.ticket import TicketCategory
from app.repositories.reference_repository import ReferenceRepository
from app.schemas.common import Page
from app.schemas.reference import ShiftRead


class ReferenceService:
    def __init__(self, db: Session) -> None:
        self.repo = ReferenceRepository(db)

    def list_ticket_categories(self) -> Sequence[TicketCategory]:
        return self.repo.list_categories()

    def list_kpis(self, *, is_active: bool | None) -> Sequence[KPI]:
        return self.repo.list_kpis(is_active=is_active)

    def list_shifts(
        self,
        *,
        date_from: date | None,
        date_to: date | None,
        pagination: Pagination,
    ) -> Page[ShiftRead]:
        """Shifts whose start falls between two business dates (inclusive)."""
        if date_from and date_to and date_from > date_to:
            raise ValidationError(
                "date_from must be on or before date_to.", code="invalid_date_range"
            )

        tz = get_business_tz()
        start_from = (
            datetime.combine(date_from, time.min, tzinfo=tz) if date_from else None
        )
        start_before = (
            datetime.combine(date_to + timedelta(days=1), time.min, tzinfo=tz)
            if date_to
            else None
        )

        items, total = self.repo.list_shifts(
            start_from=start_from,
            start_before=start_before,
            offset=pagination.offset,
            limit=pagination.limit,
        )
        return Page.create(
            [ShiftRead.model_validate(s) for s in items],
            total,
            pagination.page,
            pagination.page_size,
        )