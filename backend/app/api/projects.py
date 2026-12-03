from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import Principal, require_ceo, require_user
from app.db import get_session
from app.enums import ProjectStatus
from app.errors import ApiError, trace_id
from app.events import append_event
from app.models import Milestone, Project, utcnow
from app.schemas import MilestoneIn, MilestoneOut, ProjectIn, ProjectOut, ProjectPatch

router = APIRouter(prefix="/projects", tags=["projects"])
DB = Depends(get_session)
CEO = Depends(require_ceo)
USER = Depends(require_user)


def get_project(session: Session, project_id: int) -> Project:
    project = session.get(Project, project_id)
    if project is None:
        raise ApiError(404, "not_found", f"project {project_id} not found")
    return project


@router.get("")
def list_projects(
    include_archived: bool = False, _: Principal = USER, session: Session = DB
) -> list[ProjectOut]:
    q = select(Project).order_by(Project.id)
    if not include_archived:
        q = q.where(Project.status == ProjectStatus.ACTIVE)
    return [ProjectOut.model_validate(p) for p in session.scalars(q)]


@router.post("", status_code=201)
def create_project(
    body: ProjectIn, request: Request, p: Principal = CEO, session: Session = DB
) -> ProjectOut:
    project = Project(**body.model_dump())
    session.add(project)
    try:
        session.flush()
    except IntegrityError as e:
        raise ApiError(409, "duplicate_key", f"project key {body.key} already exists") from e
    append_event(
        session,
        actor=p.actor,
        type="project.created",
        trace_id=trace_id(request),
        project_id=project.id,
        payload=body.model_dump(mode="json"),
    )
    session.commit()
    return ProjectOut.model_validate(project)


@router.get("/{project_id}")
def read_project(project_id: int, _: Principal = USER, session: Session = DB) -> ProjectOut:
    return ProjectOut.model_validate(get_project(session, project_id))


@router.patch("/{project_id}")
def update_project(
    project_id: int, body: ProjectPatch, request: Request, p: Principal = CEO, session: Session = DB
) -> ProjectOut:
    project = get_project(session, project_id)
    changes = body.model_dump(exclude_unset=True)
    for k, v in changes.items():
        setattr(project, k, v)
    append_event(
        session,
        actor=p.actor,
        type="project.updated",
        trace_id=trace_id(request),
        project_id=project.id,
        payload=body.model_dump(mode="json", exclude_unset=True),
    )
    session.commit()
    return ProjectOut.model_validate(project)


@router.post("/{project_id}/archive")
def archive_project(
    project_id: int, request: Request, p: Principal = CEO, session: Session = DB
) -> ProjectOut:
    project = get_project(session, project_id)
    if project.status is not ProjectStatus.ARCHIVED:
        project.status = ProjectStatus.ARCHIVED
        project.archived_at = utcnow()
        append_event(
            session,
            actor=p.actor,
            type="project.archived",
            trace_id=trace_id(request),
            project_id=project.id,
        )
        session.commit()
    return ProjectOut.model_validate(project)


@router.get("/{project_id}/milestones")
def list_milestones(
    project_id: int, _: Principal = USER, session: Session = DB
) -> list[MilestoneOut]:
    get_project(session, project_id)
    q = select(Milestone).where(Milestone.project_id == project_id).order_by(Milestone.id)
    return [MilestoneOut.model_validate(m) for m in session.scalars(q)]


@router.post("/{project_id}/milestones", status_code=201)
def create_milestone(
    project_id: int, body: MilestoneIn, request: Request, p: Principal = CEO, session: Session = DB
) -> MilestoneOut:
    get_project(session, project_id)
    m = Milestone(project_id=project_id, **body.model_dump())
    session.add(m)
    session.flush()
    append_event(
        session,
        actor=p.actor,
        type="milestone.created",
        trace_id=trace_id(request),
        project_id=project_id,
        payload=body.model_dump(mode="json"),
    )
    session.commit()
    return MilestoneOut.model_validate(m)
