"""Test fixtures: isolated SQLite DB containing only the auth/settings tables."""

import os

# Must be set before importing app.core.config / app.main.
os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://u:p@localhost:5432/db")
os.environ["SUPABASE_URL"] = "https://test-project.supabase.co"
os.environ["SUPABASE_SERVICE_ROLE_KEY"] = "test-service-role-key"
os.environ["SUPABASE_STORAGE_BUCKET"] = "calls-audio"
os.environ.setdefault("AUDIO_URL_EXPIRES_SECONDS", "900")

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = PROJECT_ROOT / "backend"

sys.path.insert(0, str(BACKEND_DIR))

from datetime import date, datetime, time, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, inspect
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import hash_password
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.analysis_run import AnalysisRun
from app.models.call import Call
from app.models.selection import CallSelection, SelectionRun
from app.models.shift import Shift
from app.models.system import AppSetting
from app.models.ticket import Ticket, TicketCategory, TicketSubcategory
from app.models.user import RefreshToken, User

TEST_TABLES = [
    User.__table__,
    RefreshToken.__table__,
    AppSetting.__table__,
    Shift.__table__,
]

SELECTION_TEST_TABLES = [
    TicketCategory.__table__,
    TicketSubcategory.__table__,
    Ticket.__table__,
    Call.__table__,
    SelectionRun.__table__,
    CallSelection.__table__,
    AnalysisRun.__table__,
]

SELECTION_DAY_1 = date(2026, 12, 27)
SELECTION_DAY_2 = date(2026, 12, 28)


@pytest.fixture()
def env():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine, tables=TEST_TABLES)
    Session = sessionmaker(bind=engine, expire_on_commit=False)
    db = Session()

    # SQLite does not generate PostgreSQL IDENTITY values; assign ids in tests only.
    ids = iter(range(1, 100000))

    @event.listens_for(Session, "before_flush")
    def _assign_ids(session, flush_context, instances):
        for obj in session.new:
            pk = inspect(obj).mapper.primary_key
            if len(pk) == 1 and pk[0].name == "id" and getattr(obj, "id") is None:
                obj.id = next(ids)

    supervisor = User(
        email="supervisor@test.com",
        password_hash=hash_password("sup-secret"),
        full_name="Supervisor One",
        role="supervisor",
        is_active=True,
    )
    agent = User(
        email="agent@test.com",
        password_hash=hash_password("agent-secret"),
        full_name="Agent One",
        role="agent",
        is_active=True,
    )
    db.add_all([supervisor, agent])
    db.add_all(
        [
            Shift(id=1, name="Shift 1", start_at=time(8, 0), end_at=time(16, 0)),
            Shift(id=2, name="Shift 2", start_at=time(16, 0), end_at=time(0, 0)),
            Shift(id=3, name="Shift 3", start_at=time(0, 0), end_at=time(8, 0)),
        ]
    )
    db.commit()

    def _override_get_db():
        yield db

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as client:
        yield client, supervisor, agent
    app.dependency_overrides.clear()
    event.remove(Session, "before_flush", _assign_ids)
    db.close()
    engine.dispose()


@pytest.fixture()
def selection_env(env):
    """Extends `env` with selection tables and calls on two business dates (SQLite only)."""
    client, supervisor, agent = env
    db = next(client.app.dependency_overrides[get_db]())
    Base.metadata.create_all(db.get_bind(), tables=SELECTION_TEST_TABLES)

    category = TicketCategory(id=1, name="Cards")
    subcategory = TicketSubcategory(
        id=1,
        category_id=1,
        name="Card Issue",
        avg_duration_min=Decimal("5.00"),
        target_duration_min=Decimal("5.00"),
    )
    ticket = Ticket(
        id=1,
        subcategory_id=1,
        description="Card issue",
        resolution_status="resolved",
    )
    db.add_all([category, subcategory, ticket])
    db.add_all(
        [
            Call(
                id=1,
                agent_id=agent.id,
                ticket_id=1,
                shift_id=1,
                storage_uri="supabase://calls-audio/day1-1.aac",
                audio_format="aac",
                duration_seconds=300,
                started_at=datetime(2026, 12, 27, 9, 0, tzinfo=timezone.utc),
                business_date=SELECTION_DAY_1,
            ),
            Call(
                id=2,
                agent_id=agent.id,
                ticket_id=1,
                shift_id=1,
                storage_uri="supabase://calls-audio/day1-2.aac",
                audio_format="aac",
                duration_seconds=420,
                started_at=datetime(2026, 12, 27, 10, 0, tzinfo=timezone.utc),
                business_date=SELECTION_DAY_1,
            ),
            Call(
                id=3,
                agent_id=agent.id,
                ticket_id=1,
                shift_id=1,
                storage_uri="supabase://calls-audio/day2-1.aac",
                audio_format="aac",
                duration_seconds=360,
                started_at=datetime(2026, 12, 28, 9, 0, tzinfo=timezone.utc),
                business_date=SELECTION_DAY_2,
            ),
        ]
    )
    db.commit()
    yield client, db, agent
