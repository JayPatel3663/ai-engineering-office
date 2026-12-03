"""Task state machine (ARCHITECTURE.md §2). Pure: no DB, no I/O, so every rule is unit-testable.

The service layer gathers the facts (`GateFacts`) from the database and calls `check_transition`.
Nothing here trusts a model's claim: the facts are things like "worker-produced test evidence
passed" or "an independent reviewer approved", which the service derives from stored rows.
"""

from dataclasses import dataclass

from app.enums import RiskLevel, TaskStatus

S = TaskStatus

ALLOWED: dict[TaskStatus, frozenset[TaskStatus]] = {
    S.BACKLOG: frozenset({S.READY, S.CANCELLED}),
    S.READY: frozenset({S.ASSIGNED, S.CANCELLED}),
    S.ASSIGNED: frozenset({S.IN_PROGRESS}),
    S.IN_PROGRESS: frozenset({S.REVIEW, S.FAILED, S.BLOCKED}),
    S.BLOCKED: frozenset({S.READY, S.CANCELLED}),
    S.REVIEW: frozenset({S.TESTING, S.CHANGES_REQUESTED}),
    S.CHANGES_REQUESTED: frozenset({S.ASSIGNED}),
    S.TESTING: frozenset({S.DONE, S.CHANGES_REQUESTED}),
    S.FAILED: frozenset({S.READY}),
    S.DONE: frozenset(),
    S.CANCELLED: frozenset(),
}

TERMINAL = frozenset({S.DONE, S.CANCELLED})


@dataclass(frozen=True)
class TaskFacts:
    status: TaskStatus
    risk_level: RiskLevel
    has_acceptance_criteria: bool
    owner_agent: str | None
    approval_required: bool
    blocker: str | None
    attempts: int
    max_attempts: int


@dataclass(frozen=True)
class GateFacts:
    """Facts derived by the service layer from persisted records, not from model text."""

    dependencies_done: bool = False
    start_approval_granted: bool = False
    run_verified: bool = False  # worker: process ok + diff within allowed_paths + tests executed
    independent_review_approved: bool = False  # latest review APPROVE, reviewer != implementer
    worker_tests_passed: bool = False  # evidence(kind=test_result, produced_by=worker, passed)
    security_passed: bool = False  # required only when risk_level >= high
    reason: str = ""


class TransitionError(Exception):
    """Raised for any refused transition. `code` is stable and used by the API/tests."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def _require(cond: bool, code: str, message: str) -> None:
    if not cond:
        raise TransitionError(code, message)


def check_transition(task: TaskFacts, to: TaskStatus, gates: GateFacts) -> None:
    """Raise TransitionError unless `task.status -> to` is allowed with these facts."""
    frm = task.status
    _require(to in ALLOWED[frm], "invalid_transition", f"{frm.value} -> {to.value} not allowed")
    _require(bool(gates.reason.strip()), "reason_required", "every transition needs a reason")

    if to is S.READY:
        if frm is S.BACKLOG:
            _require(
                task.has_acceptance_criteria,
                "acceptance_criteria_required",
                "task needs testable acceptance criteria before it is ready",
            )
        if frm is S.BLOCKED:
            _require(task.blocker is None, "blocker_unresolved", "clear the blocker first")
        if frm is S.FAILED:
            _require(
                task.attempts < task.max_attempts,
                "max_attempts_reached",
                f"attempts {task.attempts}/{task.max_attempts} exhausted; needs CEO decision",
            )
        _require(gates.dependencies_done, "dependencies_not_done", "dependencies not done")

    elif to is S.ASSIGNED:
        _require(bool(task.owner_agent), "owner_required", "owner_agent must be set")

    elif to is S.IN_PROGRESS:
        _require(gates.dependencies_done, "dependencies_not_done", "dependencies not done")
        if task.approval_required:
            _require(
                gates.start_approval_granted,
                "approval_required",
                "CEO approval required before this task can start",
            )

    elif to is S.BLOCKED:
        _require(bool(task.blocker), "blocker_required", "record the blocker and its owner")

    elif to is S.REVIEW:
        _require(
            gates.run_verified,
            "run_not_verified",
            "worker verification (exit codes, diff scope, tests executed) missing",
        )

    elif to is S.TESTING:
        _require(
            gates.independent_review_approved,
            "independent_review_required",
            "needs APPROVE from a reviewer other than the implementer",
        )

    elif to is S.DONE:
        _require(
            gates.independent_review_approved,
            "independent_review_required",
            "needs APPROVE from a reviewer other than the implementer",
        )
        _require(
            gates.worker_tests_passed,
            "tests_not_passed",
            "needs passing test evidence produced by the worker",
        )
        if task.risk_level in (RiskLevel.HIGH, RiskLevel.CRITICAL):
            _require(
                gates.security_passed,
                "security_review_required",
                "high/critical risk tasks need a security PASS",
            )
