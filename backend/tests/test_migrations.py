"""Migrations: up/down/up works, models match migrations, DB-level constraints hold.

Runs on SQLite always; also on PostgreSQL when OFFICE_TEST_PG_ADMIN_URL is set
(e.g. postgresql+psycopg://office@127.0.0.1:55432/postgres). CI sets it.
"""

import os
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError

from app.models import Base

BACKEND = Path(__file__).resolve().parents[1]
EXPECTED_TABLES = {
    "users", "projects", "milestones", "agents", "tasks", "task_dependencies",
    "runs", "events", "evidence", "reviews", "approvals", "api_tokens",
}  # fmt: skip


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
    if request.param == "sqlite":
        yield f"sqlite:///{tmp_path}/mig.db"
    else:
        yield from _pg_url()


def _cfg(url: str) -> Config:
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    cfg.set_main_option("sqlalchemy.url", url)
    return cfg


def test_upgrade_downgrade_upgrade(db_url: str) -> None:
    cfg = _cfg(db_url)
    command.upgrade(cfg, "head")
    eng = create_engine(db_url)
    assert set(inspect(eng).get_table_names()) >= EXPECTED_TABLES
    command.downgrade(cfg, "base")
    assert not (EXPECTED_TABLES & set(inspect(eng).get_table_names()))
    command.upgrade(cfg, "head")
    eng.dispose()


def test_models_match_migrations(db_url: str) -> None:
    command.upgrade(_cfg(db_url), "head")
    eng = create_engine(db_url)
    with eng.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    eng.dispose()
    assert diff == [], f"models drifted from migrations (run alembic autogenerate): {diff}"


def test_db_rejects_self_review_and_bad_status(db_url: str) -> None:
    command.upgrade(_cfg(db_url), "head")
    eng = create_engine(db_url)
    with eng.begin() as c:
        c.execute(
            text(
                "INSERT INTO projects (id, key, name, owner, priority, status, is_demo, created_at) "
                "VALUES (1, 'OFF', 'Office', 'ceo', 'P1', 'active', false, CURRENT_TIMESTAMP)"
            )
        )
        c.execute(
            text(
                "INSERT INTO tasks (id, project_id, number, title, objective, context, priority, "
                "status, risk_level, allowed_paths, acceptance_criteria, deliverables, test_plan, "
                "approval_required, attempts, max_attempts, created_at, updated_at, version) VALUES "
                "(1, 1, 1, 't', '', '', 'P1', 'backlog', 'low', '[]', '[]', '[]', '{}', false, 0, 3, "
                "CURRENT_TIMESTAMP, CURRENT_TIMESTAMP, 1)"
            )
        )
    with pytest.raises(IntegrityError), eng.begin() as c:
        c.execute(
            text(
                "INSERT INTO reviews (task_id, reviewer_agent, implementer_agent, decision, findings, "
                "created_at) VALUES (1, 'backend-developer', 'backend-developer', 'APPROVE', '[]', "
                "CURRENT_TIMESTAMP)"
            )
        )
    with pytest.raises(IntegrityError), eng.begin() as c:
        c.execute(text("UPDATE tasks SET status = 'shipped_by_model' WHERE id = 1"))
    eng.dispose()
