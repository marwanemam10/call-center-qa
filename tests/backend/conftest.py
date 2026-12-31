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

from datetime import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import hash_password
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.shift import Shift
from app.models.system import AppSetting
from app.models.user import RefreshToken, User

TEST_TABLES = [
    User.__table__,
    RefreshToken.__table__,
    AppSetting.__table__,
    Shift.__table__,
]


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
            if isinstance(obj, (User, RefreshToken)) and obj.id is None:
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
