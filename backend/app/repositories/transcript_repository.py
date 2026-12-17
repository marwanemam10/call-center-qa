from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.transcript import Transcript


class TranscriptRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_call_id(self, call_id: int) -> Transcript | None:
        stmt = select(Transcript).where(Transcript.call_id == call_id)
        return self.db.scalars(stmt).first()