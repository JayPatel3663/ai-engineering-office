import os
import tempfile

# Tests must never touch a developer's database: point at a throwaway SQLite file
# before app modules read settings (get_settings is cached).
os.environ.setdefault(
    "OFFICE_DATABASE_URL", f"sqlite:///{tempfile.mkdtemp(prefix='office-test-')}/test.db"
)

import uuid  # noqa: E402
from collections.abc import Iterator  # noqa: E402
from dataclasses import dataclass  # noqa: E402
from pathlib import Path  # noqa: E402

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import Engine, create_engine, text  # noqa: E402
from sqlalchemy.orm import Session, sessionmaker  # noqa: E402

from app.auth import hash_password, issue_token, login_limiter  # noqa: E402
from app.db import get_session, make_engine  # noqa: E402
from app.enums import UserRole  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Agent, User  # noqa: E402

BACKEND = Path(__file__).resolve().parents[1]
CEO_EMAIL, CEO_PASSWORD = "ceo@example.test", "correct horse battery staple"


def _pg_url() -> Iterator[str]:
    admin = os.environ.get("OFFICE_TEST_PG_ADMIN_URL")
    if not admin:
        pytest.skip("OFFICE_TEST_PG_ADMIN_URL not set")
    name = f"office_test_{uuid.uuid4().hex[:8]}"
    eng = create_engine(admin, isolation_level="AUTOCOMMIT")
    with eng.connect() as c:
        c.execute(text(f'CREATE DATABASE "{name}"'))
    try:
        yield admin.rsplit("/", 1)[0] + "/" + name
    finally:
        with eng.connect() as c:
            c.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        eng.dispose()


@pytest.fixture(params=["sqlite", "postgresql"])
def db_url(request: pytest.FixtureRequest, tmp_path: Path) -> Iterator[str]:
    """An empty database on each backend. PostgreSQL only when OFFICE_TEST_PG_ADMIN_URL is set."""
    if request.param == "sqlite":
        yield f"sqlite:///{tmp_path}/t.db"
    else:
        yield from _pg_url()


def alembic_cfg(url: str) -> Config:
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    cfg.set_main_option("sqlalchemy.url", url)
    return cfg


@pytest.fixture
def engine(db_url: str) -> Iterator[Engine]:
    """A migrated database (real migrations, so triggers exist too)."""
    command.upgrade(alembic_cfg(db_url), "head")
    eng = make_engine(db_url)
    yield eng
    eng.dispose()


@pytest.fixture
def db(engine: Engine) -> Iterator[Session]:
    with sessionmaker(engine, expire_on_commit=False)() as s:
        yield s


@dataclass
class Office:
    client: TestClient
    db: Session
    url: str

    def login(self, email: str = CEO_EMAIL, password: str = CEO_PASSWORD) -> str:
        r = self.client.post("/api/v1/auth/login", json={"email": email, "password": password})
        assert r.status_code == 200, r.text
        csrf: str = r.json()["csrf_token"]
        self.client.headers["X-CSRF-Token"] = csrf
        return csrf

    def token(self, subject: str, scopes: list[str], days: int = 1) -> str:
        t = issue_token(self.db, subject, scopes, days)
        self.db.commit()
        return t

    def agent(self, agent_id: str) -> None:
        self.db.add(
            Agent(
                id=agent_id,
                department="eng",
                definition_path=f".claude/agents/{agent_id}.md",
                definition_sha256="0" * 64,
            )
        )
        self.db.commit()


@pytest.fixture
def office(engine: Engine, db: Session, db_url: str) -> Iterator[Office]:
    """API client on a migrated database with one CEO user (not logged in)."""
    factory = sessionmaker(engine, expire_on_commit=False)

    def _session() -> Iterator[Session]:
        with factory() as s:
            yield s

    db.add(User(email=CEO_EMAIL, password_hash=hash_password(CEO_PASSWORD), role=UserRole.CEO))
    db.commit()
    login_limiter.reset()
    app.dependency_overrides[get_session] = _session
    try:
        with TestClient(app) as client:
            yield Office(client, db, db_url)
    finally:
        app.dependency_overrides.clear()
        login_limiter.reset()
