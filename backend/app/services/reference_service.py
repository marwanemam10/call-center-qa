from collections.abc import Sequence
from datetime import date

from sqlalchemy.orm import Session

from app.api.deps import Pagination
from app.core.errors import ValidationError
from app.models.evaluation import KPI
from app.models.ticket import TicketCategory
from app.repositories.reference_repository import ReferenceRepository
from app.schemas.common import Page
from app.schemas.reference import ShiftRead, KpiRead


class ReferenceService:
    def __init__(self, db: Session) -> None:
        self.repo = ReferenceRepository(db)

    def list_ticket_categories(self) -> Sequence[TicketCategory]:
        return self.repo.list_categories()

    def list_kpis(
        self,
        *,
        is_active: bool | None,
        pagination: Pagination,
    ) -> Page[KpiRead]:
        items, total = self.repo.list_kpis(
            is_active=is_active,
            offset=pagination.offset,
            limit=pagination.limit,
        )

        return Page.create(
            [KpiRead.model_validate(kpi) for kpi in items],
            total,
            pagination.page,
            pagination.page_size,
        )

    def list_shifts(
        self,
        *,
        date_from: date | None,
        date_to: date | None,
        pagination: Pagination,
    ) -> Page[ShiftRead]:
        """Daily recurring shifts (stored as time windows). Dates are only validated for order."""
        if date_from and date_to and date_from > date_to:
            raise ValidationError(
                "date_from must be on or before date_to.", code="INVALID_DATE_RANGE"
            )

        items, total = self.repo.list_shifts(
            offset=pagination.offset,
            limit=pagination.limit,
        )
        return Page.create(
            [ShiftRead.model_validate(s) for s in items],
            total,
            pagination.page,
            pagination.page_size,
        )