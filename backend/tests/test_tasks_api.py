"""P1-05: projects -> tasks -> transitions through the API, with server-side gates."""

from datetime import timedelta
from typing import Any

from sqlalchemy import select

from app.enums import (
    ApprovalKind,
    ApprovalStatus,
    EvidenceKind,
    EvidenceProducer,
    ReviewDecision,
)
from app.events import verify_chain
from app.models import Approval, Event, Evidence, Review, Run, utcnow
from tests.conftest import Office

DEV, REVIEWER = "backend-developer", "code-reviewer"


def _project(o: Office, key: str = "OFF") -> int:
    r = o.client.post("/api/v1/projects", json={"key": key, "name": "Office"})
    assert r.status_code == 201, r.text
    return int(r.json()["id"])


def _task(o: Office, project_id: int, **extra: Any) -> dict[str, Any]:
    body = {
        "project_id": project_id,
        "title": "Add login",
        "owner_agent": DEV,
        "acceptance_criteria": ["401 without session"],
        **extra,
    }
    r = o.client.post("/api/v1/tasks", json=body)
    assert r.status_code == 201, r.text
    assert r.headers["ETag"] == f'"{r.json()["version"]}"'
    return dict(r.json())


def _move(o: Office, task: dict[str, Any], to: str, headers: dict[str, str] | None = None) -> Any:
    h = {"If-Match": f'"{task["version"]}"', **(headers or {})}
    return o.client.post(
        f"/api/v1/tasks/{task['id']}/transitions", json={"to": to, "reason": f"to {to}"}, headers=h
    )


def _ok(o: Office, task: dict[str, Any], to: str) -> dict[str, Any]:
    r = _move(o, task, to)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == to
    return dict(r.json())


def _refused(o: Office, task: dict[str, Any], to: str, code: str) -> None:
    r = _move(o, task, to)
    assert r.status_code == 409, r.text
    assert r.json()["code"] == code


def _evidence(
    o: Office,
    task_id: int,
    kind: EvidenceKind,
    passed: bool,
    producer: EvidenceProducer = EvidenceProducer.WORKER,
) -> None:
    o.db.add(Evidence(task_id=task_id, kind=kind, produced_by=producer, passed=passed))
    o.db.commit()


def _review(o: Office, task_id: int, reviewer: str, decision: ReviewDecision) -> None:
    o.db.add(
        Review(task_id=task_id, reviewer_agent=reviewer, implementer_agent=DEV, decision=decision)
    )
    o.db.commit()


def test_full_lifecycle_with_gates(office: Office) -> None:
    office.login()
    office.agent(DEV)
    t = _task(office, _project(office))
    assert t["status"] == "backlog" and t["number"] == 1
    t = _ok(office, t, "ready")
    t = _ok(office, t, "assigned")
    t = _ok(office, t, "in_progress")
    assert t["attempts"] == 1 and t["started_at"]

    _refused(office, t, "review", "run_not_verified")
    _evidence(office, t["id"], EvidenceKind.CHANGED_FILES, True)
    _evidence(office, t["id"], EvidenceKind.TEST_RESULT, True)
    t = _ok(office, t, "review")

    _refused(office, t, "testing", "independent_review_required")
    _review(office, t["id"], REVIEWER, ReviewDecision.APPROVE)
    t = _ok(office, t, "testing")
    t = _ok(office, t, "done")
    assert t["completed_at"]

    types = office.db.scalars(select(Event.type).order_by(Event.id)).all()
    assert types.count("task.transition") == 6
    assert types.count("task.transition_refused") == 2
    assert verify_chain(office.db).ok


def test_agent_claims_do_not_count(office: Office) -> None:
    """Evidence the agent wrote about itself, or a self-review, never opens a gate."""
    office.login()
    office.agent(DEV)
    t = _task(office, _project(office))
    for to in ("ready", "assigned", "in_progress"):
        t = _ok(office, t, to)
    _evidence(office, t["id"], EvidenceKind.CHANGED_FILES, True, EvidenceProducer.AGENT)
    _evidence(office, t["id"], EvidenceKind.TEST_RESULT, True, EvidenceProducer.AGENT)
    _refused(office, t, "review", "run_not_verified")
    _evidence(office, t["id"], EvidenceKind.CHANGED_FILES, True)
    _evidence(office, t["id"], EvidenceKind.TEST_RESULT, False)  # ran, but failed
    t = _ok(office, t, "review")
    # A "review" by the implementer is not independent (stored with a fake implementer name).
    office.db.add(
        Review(
            task_id=t["id"],
            reviewer_agent=DEV,
            implementer_agent="someone-else",
            decision=ReviewDecision.APPROVE,
        )
    )
    office.db.commit()
    _refused(office, t, "testing", "independent_review_required")
    _review(office, t["id"], REVIEWER, ReviewDecision.APPROVE)
    t = _ok(office, t, "testing")
    _refused(office, t, "done", "tests_not_passed")


def test_high_risk_done_needs_security_pass(office: Office) -> None:
    office.login()
    office.agent(DEV)
    t = _task(office, _project(office), risk_level="high")
    for to in ("ready", "assigned", "in_progress"):
        t = _ok(office, t, to)
    _evidence(office, t["id"], EvidenceKind.CHANGED_FILES, True)
    _evidence(office, t["id"], EvidenceKind.TEST_RESULT, True)
    t = _ok(office, t, "review")
    _review(office, t["id"], REVIEWER, ReviewDecision.APPROVE)
    t = _ok(office, t, "testing")
    _refused(office, t, "done", "security_review_required")
    _evidence(office, t["id"], EvidenceKind.SECURITY_REPORT, True, EvidenceProducer.AGENT)
    _ok(office, t, "done")


def test_invalid_transition_409(office: Office) -> None:
    office.login()
    office.agent(DEV)
    t = _task(office, _project(office))
    _refused(office, t, "done", "invalid_transition")
    t2 = _task(office, t["project_id"], acceptance_criteria=[])
    _refused(office, t2, "ready", "acceptance_criteria_required")


def test_status_cannot_be_patched(office: Office) -> None:
    office.login()
    office.agent(DEV)
    t = _task(office, _project(office))
    r = office.client.patch(
        f"/api/v1/tasks/{t['id']}",
        json={"status": "done"},
        headers={"If-Match": f'"{t["version"]}"'},
    )
    assert r.status_code == 422
    r = office.client.post(
        "/api/v1/tasks", json={"project_id": t["project_id"], "title": "x", "status": "done"}
    )
    assert r.status_code == 422


def test_optimistic_lock_412_and_428(office: Office) -> None:
    office.login()
    office.agent(DEV)
    t = _task(office, _project(office))
    url = f"/api/v1/tasks/{t['id']}"
    r = office.client.patch(url, json={"title": "v2"}, headers={"If-Match": f'"{t["version"]}"'})
    assert r.status_code == 200 and r.json()["version"] == t["version"] + 1
    # A second writer still holding the old version loses, on PATCH and on transitions.
    r = office.client.patch(url, json={"title": "v3"}, headers={"If-Match": f'"{t["version"]}"'})
    assert r.status_code == 412 and r.json()["code"] == "version_conflict"
    assert _move(office, t, "ready").status_code == 412
    assert office.client.patch(url, json={"title": "v3"}).status_code == 428


def test_dependencies_block_and_cycles_422(office: Office) -> None:
    office.login()
    office.agent(DEV)
    pid = _project(office)
    a, b, c = (_task(office, pid, title=n) for n in "abc")
    dep = "/api/v1/tasks/{}/dependencies"
    assert (
        office.client.post(dep.format(b["id"]), json={"depends_on_id": a["id"]}).status_code == 201
    )
    assert (
        office.client.post(dep.format(c["id"]), json={"depends_on_id": b["id"]}).status_code == 201
    )
    r = office.client.post(dep.format(a["id"]), json={"depends_on_id": c["id"]})  # a->c->b->a
    assert r.status_code == 422 and r.json()["code"] == "dependency_cycle"
    r = office.client.post(dep.format(a["id"]), json={"depends_on_id": a["id"]})
    assert r.status_code == 422
    other = _task(office, _project(office, "OTH"))
    r = office.client.post(dep.format(a["id"]), json={"depends_on_id": other["id"]})
    assert r.status_code == 422

    _refused(office, b, "ready", "dependencies_not_done")
    assert office.client.get(f"/api/v1/tasks/{b['id']}").json()["depends_on"] == [a["id"]]


def test_start_needs_single_use_ceo_approval(office: Office) -> None:
    office.login()
    office.agent(DEV)
    t = _task(office, _project(office), approval_required=True, max_attempts=3)
    for to in ("ready", "assigned"):
        t = _ok(office, t, to)
    _refused(office, t, "in_progress", "approval_required")

    def approve(**kw: Any) -> None:
        office.db.add(
            Approval(
                kind=ApprovalKind.TASK_START,
                requested_by="worker",
                task_id=t["id"],
                action="start",
                payload_hash="0" * 64,
                status=ApprovalStatus.APPROVED,
                **kw,
            )
        )
        office.db.commit()

    approve(expires_at=utcnow() - timedelta(minutes=1))  # expired: does not count
    _refused(office, t, "in_progress", "approval_required")
    approve()
    t = _ok(office, t, "in_progress")
    t = _ok(office, t, "failed")
    t = _ok(office, t, "ready")
    t = _ok(office, t, "assigned")
    _refused(office, t, "in_progress", "approval_required")  # approval was consumed


def test_run_token_limited_to_its_task(office: Office) -> None:
    office.login()
    office.agent(DEV)
    pid = _project(office)
    mine, other = _task(office, pid), _task(office, pid)
    run = Run(task_id=mine["id"], agent_id=DEV, backend="fake", trace_id="t")
    office.db.add(run)
    office.db.commit()
    h = {"Authorization": f"Bearer {office.token(f'run:{run.id}', ['tasks:transition'])}"}
    assert _move(office, other, "ready", h).status_code == 403
    r = _move(office, mine, "ready", h)
    assert r.status_code == 200
    ev = office.db.scalars(select(Event).where(Event.type == "task.transition")).one()
    assert ev.actor == f"token:run:{run.id}"
    no_scope = {"Authorization": f"Bearer {office.token('reader', [])}"}
    assert _move(office, r.json(), "assigned", no_scope).status_code == 403


def test_unknown_owner_agent_422_and_archived_project_409(office: Office) -> None:
    office.login()
    pid = _project(office)
    r = office.client.post(
        "/api/v1/tasks", json={"project_id": pid, "title": "x", "owner_agent": "ghost"}
    )
    assert r.status_code == 422 and r.json()["code"] == "unknown_agent"
    assert office.client.post(f"/api/v1/projects/{pid}/archive").status_code == 200
    r = office.client.post("/api/v1/tasks", json={"project_id": pid, "title": "x"})
    assert r.status_code == 409
    assert office.client.get("/api/v1/projects").json() == []
    assert len(office.client.get("/api/v1/projects?include_archived=true").json()) == 1


def test_duplicate_project_key_409_and_milestones(office: Office) -> None:
    office.login()
    pid = _project(office)
    r = office.client.post("/api/v1/projects", json={"key": "OFF", "name": "again"})
    assert r.status_code == 409
    r = office.client.post(f"/api/v1/projects/{pid}/milestones", json={"name": "M1"})
    assert r.status_code == 201
    assert [m["name"] for m in office.client.get(f"/api/v1/projects/{pid}/milestones").json()] == [
        "M1"
    ]
    r = office.client.patch(f"/api/v1/projects/{pid}", json={"name": "Renamed"})
    assert r.json()["name"] == "Renamed"
