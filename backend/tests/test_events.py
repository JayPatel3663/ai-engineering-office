"""P1-06: events are append-only in the DB, and the hash chain exposes tampering."""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.events import append_event, verify_chain

BACKEND = Path(__file__).resolve().parents[1]


def _seed(db: Session, n: int = 3) -> None:
    for i in range(n):
        append_event(db, actor="test", type="demo", payload={"i": i, "note": "héllo"})
    db.commit()


def test_update_delete_rejected(engine: Engine, db: Session) -> None:
    _seed(db)
    for sql in ("UPDATE events SET actor = 'evil'", "DELETE FROM events"):
        with pytest.raises(DBAPIError, match="append-only"), engine.begin() as c:
            c.execute(text(sql))
    if engine.dialect.name == "postgresql":
        with pytest.raises(DBAPIError, match="append-only"), engine.begin() as c:
            c.execute(text("TRUNCATE events"))
    assert verify_chain(db).ok and verify_chain(db).checked == 3


def test_chain_links_and_forks_are_impossible(engine: Engine, db: Session) -> None:
    _seed(db)
    with pytest.raises(DBAPIError), engine.begin() as c:  # a second child of the same parent
        last = c.execute(text("SELECT prev_hash FROM events ORDER BY id DESC LIMIT 1")).scalar()
        c.execute(
            text(
                "INSERT INTO events (ts, actor, type, payload, prev_hash, hash) "
                "VALUES (CURRENT_TIMESTAMP, 'x', 'fork', '{}', :p, 'h')"
            ),
            {"p": last},
        )


def _disable_guard(engine: Engine) -> None:
    """Simulate an attacker with DDL rights, to prove the chain still catches the edit."""
    with engine.begin() as c:
        if engine.dialect.name == "postgresql":
            c.execute(text("ALTER TABLE events DISABLE TRIGGER USER"))
        else:
            c.execute(text("DROP TRIGGER events_no_update"))
            c.execute(text("DROP TRIGGER events_no_delete"))


def test_edit_detected(engine: Engine, db: Session) -> None:
    _seed(db)
    _disable_guard(engine)
    with engine.begin() as c:
        c.execute(
            text("UPDATE events SET actor = 'evil' WHERE id = (SELECT MIN(id) + 1 FROM events)")
        )
    db.expire_all()
    result = verify_chain(db)
    assert not result.ok and result.problem == "content does not match its hash"


def test_deleted_row_detected(engine: Engine, db: Session) -> None:
    _seed(db)
    _disable_guard(engine)
    with engine.begin() as c:
        c.execute(text("DELETE FROM events WHERE id = (SELECT MIN(id) + 1 FROM events)"))
    db.expire_all()
    result = verify_chain(db)
    assert not result.ok and result.problem == "prev_hash does not match previous event"


def test_verify_audit_cli_exit_codes(engine: Engine, db: Session, db_url: str) -> None:
    _seed(db)
    env = {**os.environ, "OFFICE_DATABASE_URL": db_url}
    cmd = [sys.executable, "-m", "app.cli", "verify-audit"]
    ok = subprocess.run(cmd, cwd=BACKEND, env=env, capture_output=True, text=True, check=False)
    assert ok.returncode == 0 and "OK: 3 events" in ok.stdout
    _disable_guard(engine)
    with engine.begin() as c:
        c.execute(text("UPDATE events SET type = 'forged' WHERE id = (SELECT MAX(id) FROM events)"))
    bad = subprocess.run(cmd, cwd=BACKEND, env=env, capture_output=True, text=True, check=False)
    assert bad.returncode == 1 and "BROKEN" in bad.stderr


def test_cli_creates_user_without_password_in_argv(
    db_url: str, engine: Engine, db: Session
) -> None:
    env = {**os.environ, "OFFICE_DATABASE_URL": db_url}
    cmd = [sys.executable, "-m", "app.cli", "create-user", "--email", "CEO@Example.test"]
    r = subprocess.run(
        cmd,
        cwd=BACKEND,
        env=env,
        input="a long enough password\n",
        capture_output=True,
        text=True,
        check=False,
    )
    assert r.returncode == 0, r.stderr
    short = subprocess.run(
        cmd,
        cwd=BACKEND,
        env=env,
        input="short\n",
        capture_output=True,
        text=True,
        check=False,
    )
    assert short.returncode == 2
    row = db.execute(text("SELECT email, password_hash FROM users")).one()
    assert row.email == "ceo@example.test" and row.password_hash.startswith("$argon2id$")
