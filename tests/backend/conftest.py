"""Test fixtures: isolated SQLite DB containing only the auth/settings tables."""

import os

# Must be set before importing app.core.config / app.main.
os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://u:p@localhost:5432/db")
os.environ["SUPABASE_URL"] = "https://test-project.supabase.co"
os.environ["SUPABASE_SERVICE_ROLE_KEY"] = "test-service-role-key"
os.environ["SUPABASE_STORAGE_BUCKET"] = "calls-audio"

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = PROJECT_ROOT / "backend"

sys.path.insert(0, str(BACKEND_DIR))

from datetime import date, datetime, time, timezone, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete, event, inspect, select, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import create_access_token, hash_password
from app.core.time import utc_now
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.analysis_run import AnalysisRun, PipelineStageEvent
from app.models.call import Call
from app.models.evaluation import (
    ComplianceResult,
    EvaluationScore,
    KPI,
    KPIScore,
    QCReview,
    SentimentResult,
    SupervisorResult,
    TicketValidationResult,
)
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
    PipelineStageEvent.__table__,
    ComplianceResult.__table__,
    TicketValidationResult.__table__,
    SentimentResult.__table__,
    SupervisorResult.__table__,
    KPI.__table__,
    EvaluationScore.__table__,
    KPIScore.__table__,
    QCReview.__table__,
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

    @event.listens_for(engine, "connect")
    def _register_pg_compat_functions(dbapi_connection, _connection_record):
        # Some model CHECK constraints use PostgreSQL's btrim().
        dbapi_connection.create_function(
            "btrim", 1, lambda value: value.strip() if isinstance(value, str) else value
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
    # PostgreSQL partial index (`status IN ('pending', 'processing')`) becomes a
    # full unique index on SQLite, which would prevent retry runs in tests.
    db.execute(text("DROP INDEX IF EXISTS uq_analysis_runs_active_per_selection"))
    db.commit()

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


@pytest.fixture()
def analysis_env(selection_env):
    """Extends `selection_env` with stage events, evaluation scores and both users."""
    client, db, agent = selection_env
    supervisor = db.scalars(select(User).where(User.role == "supervisor")).first()
    return client, db, supervisor, agent


class Phase2Seeder:
    """Small seeding helper shared by monitoring and dashboard tests."""

    def __init__(self, db, supervisor, agent):
        self.db = db
        self.supervisor = supervisor
        self.agent = agent
        self._counter = iter(range(1, 100000))
        self.selection_run = SelectionRun(
            shift_id=1,
            business_date=date(2026, 12, 27),
            started_at=utc_now() - timedelta(days=1),
            random_seed=1,
            status="failed",  # excluded from the active selection-run unique index
        )
        db.add(self.selection_run)
        db.commit()

    def headers(self, user=None):
        return {"Authorization": f"Bearer {create_access_token((user or self.supervisor).id)}"}

    def new_agent(self, full_name: str) -> User:
        user = User(
            email=f"{full_name.lower().replace(' ', '.')}@test.com",
            password_hash=hash_password("secret"),
            full_name=full_name,
            role="agent",
            is_active=True,
        )
        self.db.add(user)
        self.db.commit()
        return user

    def call(self, agent=None, started_at=None) -> Call:
        n = next(self._counter)
        started = started_at or (utc_now() - timedelta(hours=1))
        call = Call(
            agent_id=(agent or self.agent).id,
            ticket_id=1,
            shift_id=1,
            storage_uri=f"supabase://calls-audio/phase2-{n}.aac",
            audio_format="aac",
            duration_seconds=300,
            started_at=started,
            business_date=started.date(),
        )
        self.db.add(call)
        self.db.commit()
        return call

    def selection(self, call, agent=None, slot_type="random") -> CallSelection:
        row = CallSelection(
            selection_run_id=self.selection_run.id,
            call_id=call.id,
            agent_id=(agent or self.agent).id,
            shift_id=1,
            slot_type=slot_type,
            duration_ratio=Decimal("1.000"),
            selected_at=utc_now() - timedelta(hours=1),
        )
        self.db.add(row)
        self.db.commit()
        return row

    def run(
        self,
        selection,
        status: str,
        *,
        attempt: int = 1,
        created_at=None,
        started_at=None,
        finished_at=None,
        current_stage_key=None,
        score=None,
    ) -> AnalysisRun:
        run = AnalysisRun(
            call_selection_id=selection.id,
            attempt=attempt,
            status=status,
            current_stage_key=current_stage_key,
            created_at=created_at or utc_now(),
            started_at=started_at,
            finished_at=finished_at,
        )
        self.db.add(run)
        self.db.flush()
        if score is not None:
            self.db.add(
                EvaluationScore(
                    analysis_run_id=run.id,
                    total_score=Decimal(str(score)),
                    scored_at=created_at or utc_now(),
                )
            )
        self.db.commit()
        return run

    def event(
        self,
        run,
        stage_key: str,
        status: str,
        *,
        created_at=None,
        message: str | None = None,
    ) -> PipelineStageEvent:
        row = PipelineStageEvent(
            analysis_run_id=run.id,
            stage_key=stage_key,
            status=status,
            created_at=created_at or utc_now(),
            message=message,
        )
        self.db.add(row)
        self.db.commit()
        return row


@pytest.fixture()
def phase2_env(analysis_env):
    """Monitoring/dashboard test environment with seeding helpers."""
    client, db, supervisor, agent = analysis_env
    return client, db, supervisor, agent, Phase2Seeder(db, supervisor, agent)


@pytest.fixture()
def dashboard_env(phase2_env):
    """Phase 2 environment without the fixed-date seeded calls (30d/7d windows)."""
    client, db, supervisor, agent, seed = phase2_env
    db.execute(delete(Call))
    db.commit()
    return client, db, supervisor, agent, seed
