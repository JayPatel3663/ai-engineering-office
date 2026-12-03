"""Task rules that need the database: gate facts, transitions, dependencies.

Status changes happen only in `transition_task`, which asks `statemachine.check_transition`.
Gate facts come from stored rows (worker evidence, reviews, approvals), never from model text.
Evidence and reviews count only for the current attempt: rows created after `started_at`.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.enums import (
    ApprovalKind,
    ApprovalStatus,
    EvidenceKind,
    EvidenceProducer,
    ReviewDecision,
    TaskStatus,
)
from app.errors import ApiError
from app.events import append_event
from app.models import Approval, Evidence, Review, Task, TaskDependency, utcnow
from app.statemachine import GateFacts, TaskFacts, TransitionError, check_transition

S = TaskStatus


def check_version(task: Task, if_match: str | None) -> None:
    """Optimistic lock: the client must send the version it last read (ETag / If-Match)."""
    if if_match is None:
        raise ApiError(428, "precondition_required", "send If-Match with the task version")
    if if_match.strip('W/"') != str(task.version):
        raise ApiError(412, "version_conflict", f"task is at version {task.version}")


def dependency_ids(session: Session, task_id: int) -> list[int]:
    return list(
        session.scalars(
            select(TaskDependency.depends_on_id).where(TaskDependency.task_id == task_id)
        )
    )


def _dependencies_done(session: Session, task: Task) -> bool:
    open_dep = session.scalar(
        select(Task.id)
        .join(TaskDependency, TaskDependency.depends_on_id == Task.id)
        .where(TaskDependency.task_id == task.id, Task.status != S.DONE)
        .limit(1)
    )
    return open_dep is None


def _start_approval(session: Session, task: Task) -> Approval | None:
    now = utcnow()
    for a in session.scalars(
        select(Approval).where(
            Approval.task_id == task.id,
            Approval.kind == ApprovalKind.TASK_START,
            Approval.status == ApprovalStatus.APPROVED,
            Approval.consumed_at.is_(None),
        )
    ):
        exp = a.expires_at
        if exp is None or (exp if exp.tzinfo else exp.replace(tzinfo=now.tzinfo)) > now:
            return a
    return None


def _latest_evidence(
    session: Session, task: Task, kind: EvidenceKind, producer: EvidenceProducer | None
) -> Evidence | None:
    if task.started_at is None:
        return None
    q = select(Evidence).where(
        Evidence.task_id == task.id, Evidence.kind == kind, Evidence.created_at >= task.started_at
    )
    if producer is not None:
        q = q.where(Evidence.produced_by == producer)
    return session.scalar(q.order_by(Evidence.id.desc()).limit(1))


def _independent_review_approved(session: Session, task: Task) -> bool:
    if task.started_at is None or task.owner_agent is None:
        return False
    latest = session.scalar(
        select(Review)
        .where(Review.task_id == task.id, Review.created_at >= task.started_at)
        .order_by(Review.id.desc())
        .limit(1)
    )
    return (
        latest is not None
        and latest.decision is ReviewDecision.APPROVE
        and latest.reviewer_agent != task.owner_agent
    )


def gate_facts(session: Session, task: Task, reason: str) -> GateFacts:
    W = EvidenceProducer.WORKER
    scope = _latest_evidence(session, task, EvidenceKind.CHANGED_FILES, W)
    tests = _latest_evidence(session, task, EvidenceKind.TEST_RESULT, W)
    # Security PASS is a reviewer decision (security agent), so any producer counts. P1-09
    # tightens this to the security role once agent identities are registered (P1-10).
    security = _latest_evidence(session, task, EvidenceKind.SECURITY_REPORT, None)
    return GateFacts(
        dependencies_done=_dependencies_done(session, task),
        start_approval_granted=_start_approval(session, task) is not None,
        run_verified=bool(scope and scope.passed) and tests is not None,
        independent_review_approved=_independent_review_approved(session, task),
        worker_tests_passed=bool(tests and tests.passed),
        security_passed=bool(security and security.passed),
        reason=reason,
    )


def transition_task(
    session: Session, task: Task, to: TaskStatus, reason: str, actor: str, trace_id: str
) -> Task:
    """Apply one status change, or raise ApiError(409) with the state machine's code.

    A refused attempt is still recorded: the refusal event is committed before raising.
    """
    frm = task.status
    facts = TaskFacts(
        status=frm,
        risk_level=task.risk_level,
        has_acceptance_criteria=bool(task.acceptance_criteria),
        owner_agent=task.owner_agent,
        approval_required=task.approval_required,
        blocker=task.blocker,
        attempts=task.attempts,
        max_attempts=task.max_attempts,
    )
    try:
        check_transition(facts, to, gate_facts(session, task, reason))
    except TransitionError as e:
        session.rollback()
        append_event(
            session,
            actor=actor,
            type="task.transition_refused",
            trace_id=trace_id,
            project_id=task.project_id,
            task_id=task.id,
            payload={"from": frm.value, "to": to.value, "code": e.code, "reason": reason},
        )
        session.commit()
        raise ApiError(409, e.code, str(e)) from e

    now = utcnow()
    if to is S.IN_PROGRESS:
        task.attempts += 1
        task.started_at = now
        if task.approval_required:
            approval = _start_approval(session, task)
            assert approval is not None  # check_transition required it
            approval.consumed_at = now
    if to is S.DONE:
        task.completed_at = now
    task.status = to
    session.flush()  # version bump; a concurrent writer gets StaleDataError -> 412
    append_event(
        session,
        actor=actor,
        type="task.transition",
        trace_id=trace_id,
        project_id=task.project_id,
        task_id=task.id,
        payload={"from": frm.value, "to": to.value, "reason": reason, "version": task.version},
    )
    return task


def add_dependency(session: Session, task: Task, depends_on: Task) -> None:
    """Add `task` depends on `depends_on`. 422 if it would create a cycle."""
    if depends_on.id == task.id:
        raise ApiError(422, "dependency_cycle", "a task cannot depend on itself")
    if depends_on.project_id != task.project_id:
        raise ApiError(422, "dependency_cross_project", "dependencies stay inside one project")
    if task.status in (S.DONE, S.CANCELLED):
        raise ApiError(409, "task_closed", "task is closed")
    # Cycle if `task` is reachable from `depends_on` by following existing edges.
    seen, frontier = {depends_on.id}, [depends_on.id]
    while frontier:
        nxt = list(
            session.scalars(
                select(TaskDependency.depends_on_id).where(TaskDependency.task_id.in_(frontier))
            )
        )
        if task.id in nxt:
            raise ApiError(422, "dependency_cycle", "this dependency would create a cycle")
        frontier = [i for i in nxt if i not in seen]
        seen.update(frontier)
    if session.get(TaskDependency, (task.id, depends_on.id)) is None:
        session.add(TaskDependency(task_id=task.id, depends_on_id=depends_on.id))
