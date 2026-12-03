"""Table-driven tests: every (from, to) pair, plus each gate failing in isolation."""

import itertools
from dataclasses import replace

import pytest

from app.enums import RiskLevel, TaskStatus
from app.statemachine import ALLOWED, GateFacts, TaskFacts, TransitionError, check_transition

S = TaskStatus

# The exact lifecycle from ARCHITECTURE.md §2. If this test fails, the diagram and code disagree.
EXPECTED_EDGES = {
    (S.BACKLOG, S.READY),
    (S.BACKLOG, S.CANCELLED),
    (S.READY, S.ASSIGNED),
    (S.READY, S.CANCELLED),
    (S.ASSIGNED, S.IN_PROGRESS),
    (S.IN_PROGRESS, S.REVIEW),
    (S.IN_PROGRESS, S.FAILED),
    (S.IN_PROGRESS, S.BLOCKED),
    (S.BLOCKED, S.READY),
    (S.BLOCKED, S.CANCELLED),
    (S.REVIEW, S.TESTING),
    (S.REVIEW, S.CHANGES_REQUESTED),
    (S.CHANGES_REQUESTED, S.ASSIGNED),
    (S.TESTING, S.DONE),
    (S.TESTING, S.CHANGES_REQUESTED),
    (S.FAILED, S.READY),
}

ALL_GATES = GateFacts(
    dependencies_done=True,
    start_approval_granted=True,
    run_verified=True,
    independent_review_approved=True,
    worker_tests_passed=True,
    security_passed=True,
    reason="test",
)


def task(status: TaskStatus, **kw: object) -> TaskFacts:
    base = TaskFacts(
        status=status,
        risk_level=RiskLevel.LOW,
        has_acceptance_criteria=True,
        owner_agent="backend-developer",
        approval_required=False,
        blocker="waiting on X" if status is S.IN_PROGRESS else None,
        attempts=0,
        max_attempts=3,
    )
    return replace(base, **kw)  # type: ignore[arg-type]


def test_allowed_table_matches_documented_lifecycle() -> None:
    actual = {(f, t) for f, tos in ALLOWED.items() for t in tos}
    assert actual == EXPECTED_EDGES


@pytest.mark.parametrize(("frm", "to"), sorted(itertools.product(S, S)))
def test_every_pair(frm: TaskStatus, to: TaskStatus) -> None:
    if (frm, to) in EXPECTED_EDGES:
        check_transition(task(frm), to, ALL_GATES)  # all gates satisfied -> must pass
    else:
        with pytest.raises(TransitionError) as e:
            check_transition(task(frm), to, ALL_GATES)
        assert e.value.code == "invalid_transition"


def test_terminal_states_have_no_exits() -> None:
    assert ALLOWED[S.DONE] == frozenset()
    assert ALLOWED[S.CANCELLED] == frozenset()


# (from, to, task overrides, gate overrides, expected error code)
GATE_CASES = [
    (S.BACKLOG, S.READY, {}, {"reason": "  "}, "reason_required"),
    (S.BACKLOG, S.READY, {"has_acceptance_criteria": False}, {}, "acceptance_criteria_required"),
    (S.BACKLOG, S.READY, {}, {"dependencies_done": False}, "dependencies_not_done"),
    (S.BLOCKED, S.READY, {"blocker": "still blocked"}, {}, "blocker_unresolved"),
    (S.BLOCKED, S.READY, {}, {"dependencies_done": False}, "dependencies_not_done"),
    (S.FAILED, S.READY, {"attempts": 3, "max_attempts": 3}, {}, "max_attempts_reached"),
    (S.READY, S.ASSIGNED, {"owner_agent": None}, {}, "owner_required"),
    (S.CHANGES_REQUESTED, S.ASSIGNED, {"owner_agent": ""}, {}, "owner_required"),
    (S.ASSIGNED, S.IN_PROGRESS, {}, {"dependencies_done": False}, "dependencies_not_done"),
    (
        S.ASSIGNED, S.IN_PROGRESS, {"approval_required": True},
        {"start_approval_granted": False}, "approval_required",
    ),
    (S.IN_PROGRESS, S.BLOCKED, {"blocker": None}, {}, "blocker_required"),
    (S.IN_PROGRESS, S.REVIEW, {}, {"run_verified": False}, "run_not_verified"),
    (
        S.REVIEW, S.TESTING, {}, {"independent_review_approved": False},
        "independent_review_required",
    ),
    (
        S.TESTING, S.DONE, {}, {"independent_review_approved": False},
        "independent_review_required",
    ),
    (S.TESTING, S.DONE, {}, {"worker_tests_passed": False}, "tests_not_passed"),
    (
        S.TESTING, S.DONE, {"risk_level": RiskLevel.HIGH}, {"security_passed": False},
        "security_review_required",
    ),
    (
        S.TESTING, S.DONE, {"risk_level": RiskLevel.CRITICAL}, {"security_passed": False},
        "security_review_required",
    ),
]  # fmt: skip


@pytest.mark.parametrize(("frm", "to", "tkw", "gkw", "code"), GATE_CASES)
def test_gate_refuses(
    frm: TaskStatus, to: TaskStatus, tkw: dict[str, object], gkw: dict[str, object], code: str
) -> None:
    with pytest.raises(TransitionError) as e:
        check_transition(task(frm, **tkw), to, replace(ALL_GATES, **gkw))  # type: ignore[arg-type]
    assert e.value.code == code


def test_low_risk_done_does_not_need_security() -> None:
    check_transition(task(S.TESTING), S.DONE, replace(ALL_GATES, security_passed=False))


def test_no_approval_needed_when_not_required() -> None:
    check_transition(
        task(S.ASSIGNED), S.IN_PROGRESS, replace(ALL_GATES, start_approval_granted=False)
    )


def test_failed_retry_allowed_below_max_attempts() -> None:
    check_transition(task(S.FAILED, attempts=2, max_attempts=3), S.READY, ALL_GATES)
