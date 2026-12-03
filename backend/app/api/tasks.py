from fastapi import APIRouter, Depends, Header, Request, Response
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from app.api.projects import get_project
from app.auth import Principal, require_ceo, require_ceo_or_scope, require_user
from app.db import get_session
from app.enums import Priority, ProjectStatus, TaskStatus
from app.errors import ApiError, trace_id
from app.events import append_event
from app.models import Agent, Milestone, Run, Task
from app.schemas import DependencyIn, TaskIn, TaskOut, TaskPatch, TransitionIn
from app.task_service import add_dependency, check_version, dependency_ids, transition_task

router = APIRouter(prefix="/tasks", tags=["tasks"])
DB = Depends(get_session)
CEO = Depends(require_ceo)
USER = Depends(require_user)
TRANSITIONER = Depends(require_ceo_or_scope("tasks:transition"))
IF_MATCH = Header(default=None, alias="If-Match")


def _get_task(session: Session, task_id: int) -> Task:
    task = session.get(Task, task_id)
    if task is None:
        raise ApiError(404, "not_found", f"task {task_id} not found")
    return task


def _out(session: Session, task: Task, response: Response | None = None) -> TaskOut:
    if response is not None:
        response.headers["ETag"] = f'"{task.version}"'
    out = TaskOut.model_validate(task)
    out.depends_on = dependency_ids(session, task.id)
    return out


def _check_milestone(session: Session, project_id: int, milestone_id: int | None) -> None:
    if milestone_id is None:
        return
    m = session.get(Milestone, milestone_id)
    if m is None or m.project_id != project_id:
        raise ApiError(422, "bad_milestone", "milestone not found in this project")


def _check_agent(session: Session, agent_id: str | None) -> None:
    if agent_id is not None and session.get(Agent, agent_id) is None:
        raise ApiError(422, "unknown_agent", f"agent {agent_id} is not in the registry")


@router.get("")
def list_tasks(
    project_id: int | None = None,
    status: TaskStatus | None = None,
    owner_agent: str | None = None,
    priority: Priority | None = None,
    _: Principal = USER,
    session: Session = DB,
) -> list[TaskOut]:
    q = select(Task).order_by(Task.project_id, Task.number)
    if project_id is not None:
        q = q.where(Task.project_id == project_id)
    if status is not None:
        q = q.where(Task.status == status)
    if owner_agent is not None:
        q = q.where(Task.owner_agent == owner_agent)
    if priority is not None:
        q = q.where(Task.priority == priority)
    # shortcut: one dependency query per task; fine for an office-sized backlog.
    return [_out(session, t) for t in session.scalars(q.limit(1000))]


@router.post("", status_code=201)
def create_task(
    body: TaskIn, request: Request, response: Response, p: Principal = CEO, session: Session = DB
) -> TaskOut:
    project = get_project(session, body.project_id)
    if project.status is not ProjectStatus.ACTIVE:
        raise ApiError(409, "project_archived", "project is archived")
    _check_milestone(session, project.id, body.milestone_id)
    _check_agent(session, body.owner_agent)
    number = (
        session.scalar(select(func.max(Task.number)).where(Task.project_id == project.id)) or 0
    ) + 1
    task = Task(**body.model_dump(), number=number)  # status defaults to backlog
    session.add(task)
    try:
        session.flush()
    except IntegrityError as e:  # a concurrent create took the same number
        session.rollback()
        raise ApiError(409, "conflict", "could not create task; retry") from e
    append_event(
        session,
        actor=p.actor,
        type="task.created",
        trace_id=trace_id(request),
        project_id=project.id,
        task_id=task.id,
        payload={"number": number, "title": task.title},
    )
    session.commit()
    return _out(session, task, response)


@router.get("/{task_id}")
def read_task(
    task_id: int, response: Response, _: Principal = USER, session: Session = DB
) -> TaskOut:
    return _out(session, _get_task(session, task_id), response)


@router.patch("/{task_id}")
def update_task(
    task_id: int,
    body: TaskPatch,
    request: Request,
    response: Response,
    if_match: str | None = IF_MATCH,
    p: Principal = CEO,
    session: Session = DB,
) -> TaskOut:
    task = _get_task(session, task_id)
    if task.status in (TaskStatus.DONE, TaskStatus.CANCELLED):
        raise ApiError(409, "task_closed", "closed tasks cannot be edited")
    check_version(task, if_match)
    changes = body.model_dump(exclude_unset=True)
    if "milestone_id" in changes:
        _check_milestone(session, task.project_id, changes["milestone_id"])
    if "owner_agent" in changes:
        _check_agent(session, changes["owner_agent"])
    for k, v in changes.items():
        setattr(task, k, v)
    try:
        session.flush()
    except StaleDataError as e:
        session.rollback()
        raise ApiError(412, "version_conflict", "task changed concurrently; reload") from e
    append_event(
        session,
        actor=p.actor,
        type="task.updated",
        trace_id=trace_id(request),
        project_id=task.project_id,
        task_id=task.id,
        payload={"fields": sorted(changes), "version": task.version},
    )
    session.commit()
    return _out(session, task, response)


def _check_run_token_scope(session: Session, p: Principal, task: Task) -> None:
    """A run token (`run:<id>`) may only move its own run's task."""
    subject = p.token_subject
    if subject is None or not subject.startswith("run:"):
        return
    run_id = subject.removeprefix("run:")
    run = session.get(Run, int(run_id)) if run_id.isdigit() else None
    if run is None or run.task_id != task.id:
        raise ApiError(403, "forbidden", "run token is limited to its own task")


@router.post("/{task_id}/transitions")
def transition(
    task_id: int,
    body: TransitionIn,
    request: Request,
    response: Response,
    if_match: str | None = IF_MATCH,
    p: Principal = TRANSITIONER,
    session: Session = DB,
) -> TaskOut:
    """The only way to change a task's status. 409 refused, 412 stale version."""
    task = _get_task(session, task_id)
    _check_run_token_scope(session, p, task)
    check_version(task, if_match)
    try:
        transition_task(session, task, body.to, body.reason, p.actor, trace_id(request))
        session.commit()
    except StaleDataError as e:
        session.rollback()
        raise ApiError(412, "version_conflict", "task changed concurrently; reload") from e
    return _out(session, task, response)


@router.post("/{task_id}/dependencies", status_code=201)
def create_dependency(
    task_id: int, body: DependencyIn, request: Request, p: Principal = CEO, session: Session = DB
) -> TaskOut:
    task = _get_task(session, task_id)
    add_dependency(session, task, _get_task(session, body.depends_on_id))
    append_event(
        session,
        actor=p.actor,
        type="task.dependency_added",
        trace_id=trace_id(request),
        project_id=task.project_id,
        task_id=task.id,
        payload={"depends_on_id": body.depends_on_id},
    )
    session.commit()
    return _out(session, task)
