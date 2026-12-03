"""Request/response bodies. Inputs forbid unknown fields, so `status` can never be smuggled in."""

from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.enums import Priority, ProjectStatus, RiskLevel, TaskStatus


class In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- auth ---
class LoginIn(In):
    email: str = Field(max_length=320)
    password: str = Field(max_length=1024)


class LoginOut(BaseModel):
    csrf_token: str
    role: str


class MeOut(BaseModel):
    actor: str
    role: str | None
    scopes: list[str]


# --- projects ---
class ProjectIn(In):
    key: str = Field(pattern=r"^[A-Z][A-Z0-9]{1,15}$")
    name: str = Field(min_length=1, max_length=200)
    owner: str = Field(default="ceo", max_length=100)
    priority: Priority = Priority.P2
    is_demo: bool = False


class ProjectPatch(In):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    owner: str | None = Field(default=None, max_length=100)
    priority: Priority | None = None


class ProjectOut(Out):
    id: int
    key: str
    name: str
    owner: str
    priority: Priority
    status: ProjectStatus
    is_demo: bool
    created_at: datetime
    archived_at: datetime | None


class MilestoneIn(In):
    name: str = Field(min_length=1, max_length=200)
    due_date: date | None = None


class MilestoneOut(Out):
    id: int
    project_id: int
    name: str
    due_date: date | None
    status: str


# --- tasks ---
class TaskFields(In):
    milestone_id: int | None = None
    objective: str = Field(default="", max_length=20_000)
    context: str = Field(default="", max_length=50_000)
    owner_agent: str | None = Field(default=None, max_length=64)
    priority: Priority = Priority.P2
    risk_level: RiskLevel = RiskLevel.LOW
    allowed_paths: list[str] = Field(default_factory=list, max_length=200)
    acceptance_criteria: list[str] = Field(default_factory=list, max_length=100)
    deliverables: list[str] = Field(default_factory=list, max_length=100)
    test_plan: dict[str, Any] = Field(default_factory=dict)
    approval_required: bool = False
    max_attempts: int = Field(default=3, ge=1, le=20)
    due_date: date | None = None


class TaskIn(TaskFields):
    project_id: int
    title: str = Field(min_length=1, max_length=300)


class TaskPatch(In):
    """Every field optional. `status` is absent on purpose: use /transitions."""

    title: str | None = Field(default=None, min_length=1, max_length=300)
    milestone_id: int | None = None
    objective: str | None = Field(default=None, max_length=20_000)
    context: str | None = Field(default=None, max_length=50_000)
    owner_agent: str | None = Field(default=None, max_length=64)
    priority: Priority | None = None
    risk_level: RiskLevel | None = None
    allowed_paths: list[str] | None = Field(default=None, max_length=200)
    acceptance_criteria: list[str] | None = Field(default=None, max_length=100)
    deliverables: list[str] | None = Field(default=None, max_length=100)
    test_plan: dict[str, Any] | None = None
    approval_required: bool | None = None
    blocker: str | None = Field(default=None, max_length=5_000)
    max_attempts: int | None = Field(default=None, ge=1, le=20)
    due_date: date | None = None


class TaskOut(Out):
    id: int
    project_id: int
    number: int
    milestone_id: int | None
    title: str
    objective: str
    context: str
    owner_agent: str | None
    priority: Priority
    status: TaskStatus
    risk_level: RiskLevel
    allowed_paths: list[str]
    branch: str | None
    acceptance_criteria: list[str]
    deliverables: list[str]
    test_plan: dict[str, Any]
    approval_required: bool
    blocker: str | None
    attempts: int
    max_attempts: int
    due_date: date | None
    created_at: datetime
    updated_at: datetime
    started_at: datetime | None
    completed_at: datetime | None
    version: int
    depends_on: list[int] = []


class TransitionIn(In):
    to: TaskStatus
    reason: str = Field(min_length=1, max_length=5_000)


class DependencyIn(In):
    depends_on_id: int
