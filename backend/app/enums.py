from enum import StrEnum


class TaskStatus(StrEnum):
    BACKLOG = "backlog"
    READY = "ready"
    ASSIGNED = "assigned"
    IN_PROGRESS = "in_progress"
    REVIEW = "review"
    TESTING = "testing"
    DONE = "done"
    BLOCKED = "blocked"
    CHANGES_REQUESTED = "changes_requested"
    FAILED = "failed"
    CANCELLED = "cancelled"


class RiskLevel(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class Priority(StrEnum):
    P0 = "P0"
    P1 = "P1"
    P2 = "P2"
    P3 = "P3"


class ProjectStatus(StrEnum):
    ACTIVE = "active"
    ARCHIVED = "archived"


class RunStatus(StrEnum):
    STARTING = "starting"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"
    TIMED_OUT = "timed_out"


class AgentStatus(StrEnum):
    """Derived from runs/tasks, never stored as free text (see ARCHITECTURE.md §2)."""

    IDLE = "idle"
    ASSIGNED = "assigned"
    WORKING = "working"
    REVIEW = "review"
    TESTING = "testing"
    BLOCKED = "blocked"
    FAILED = "failed"
    COMPLETED = "completed"


class ReviewDecision(StrEnum):
    APPROVE = "APPROVE"
    REQUEST_CHANGES = "REQUEST_CHANGES"


class EvidenceKind(StrEnum):
    TEST_RESULT = "test_result"
    CHANGED_FILES = "changed_files"
    REVIEW = "review"
    SECURITY_REPORT = "security_report"
    ARTIFACT = "artifact"


class EvidenceProducer(StrEnum):
    WORKER = "worker"
    AGENT = "agent"


class ApprovalKind(StrEnum):
    DEPLOY = "deploy"
    DESTRUCTIVE = "destructive"
    CREDENTIALS = "credentials"
    EXTERNAL = "external"
    PAID = "paid"
    SCOPE = "scope"
    RISK_ACCEPTANCE = "risk_acceptance"
    TOOL_CALL = "tool_call"
    TASK_START = "task_start"


class ApprovalStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"


class UserRole(StrEnum):
    CEO = "ceo"
    VIEWER = "viewer"
