"""Append-only, hash-chained audit log (P1-06, THREAT_MODEL T3).

`append_event` is the only writer. It runs inside the caller's transaction, so an event commits
or rolls back together with the change it records.
"""

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.models import Event, utcnow

# Arbitrary constant: serializes chain appends across PostgreSQL connections.
_CHAIN_LOCK_KEY = 0x0FF1CE


def _ts(dt: datetime) -> str:
    """Canonical UTC timestamp. SQLite hands back naive datetimes, PostgreSQL aware ones."""
    if dt.tzinfo is not None:
        dt = dt.astimezone(UTC).replace(tzinfo=None)
    return dt.isoformat(timespec="microseconds")


def compute_hash(ev: Event) -> str:
    body = {
        "prev_hash": ev.prev_hash,
        "ts": _ts(ev.ts),
        "trace_id": ev.trace_id,
        "project_id": ev.project_id,
        "task_id": ev.task_id,
        "run_id": ev.run_id,
        "agent_id": ev.agent_id,
        "actor": ev.actor,
        "type": ev.type,
        "payload": ev.payload,
    }
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode()).hexdigest()


def append_event(
    session: Session,
    *,
    actor: str,
    type: str,
    payload: dict[str, Any] | None = None,
    trace_id: str | None = None,
    project_id: int | None = None,
    task_id: int | None = None,
    run_id: int | None = None,
    agent_id: str | None = None,
) -> Event:
    if session.get_bind().dialect.name == "postgresql":
        session.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": _CHAIN_LOCK_KEY})
    # shortcut: SQLite (dev/tests) relies on its single-writer lock plus the unique prev_hash.
    prev = session.scalar(select(Event.hash).order_by(Event.id.desc()).limit(1))
    ev = Event(
        ts=utcnow(),
        trace_id=trace_id,
        project_id=project_id,
        task_id=task_id,
        run_id=run_id,
        agent_id=agent_id,
        actor=actor,
        type=type,
        payload=payload or {},
        prev_hash=prev,
    )
    ev.hash = compute_hash(ev)
    session.add(ev)
    session.flush()
    return ev


@dataclass(frozen=True)
class AuditResult:
    ok: bool
    checked: int
    bad_event_id: int | None = None
    problem: str = ""


def verify_chain(session: Session) -> AuditResult:
    prev: str | None = None
    checked = 0
    for ev in session.scalars(select(Event).order_by(Event.id)).yield_per(500):
        if ev.prev_hash != prev:
            return AuditResult(False, checked, ev.id, "prev_hash does not match previous event")
        if ev.hash != compute_hash(ev):
            return AuditResult(False, checked, ev.id, "content does not match its hash")
        prev = ev.hash
        checked += 1
    return AuditResult(True, checked)
