# Target Architecture (Phase 0 proposal: awaiting CEO approval)

Status: **PROPOSED**. Nothing in this file is implemented yet. See `IMPLEMENTATION_STATUS.md`.

## 1. Shape of the system

Three parts. Each can be tested on its own.

| Part | What it is | Tech |
|---|---|---|
| **Control plane** | Source of truth: projects, tasks, agents, runs, approvals, evidence, append-only events. Enforces the state machine and approval gates **server-side**. | Python 3.12 + FastAPI, SQLAlchemy 2 + Alembic, PostgreSQL (SQLite for tests/dev) |
| **Execution plane** | A worker that claims `ready` tasks, creates an isolated git worktree, launches a Claude Code session with only the task contract and allowed tools, streams events back, then **verifies independently** (runs the task's test commands itself and diffs the files touched). | Python worker process. Pluggable `AgentBackend`: (a) `claude -p --output-format stream-json` subprocess, (b) `claude-agent-sdk` 0.2.189 |
| **Dashboard** | Read views plus CEO actions (approve/reject, create projects/tasks). Shows only data from the API, never chat text. | Next.js + TypeScript, SSE for live updates |

There is **no Redis** at first. The worker claims tasks with `SELECT … FOR UPDATE SKIP LOCKED` (Postgres) and a lease column. This is one fewer service, and it adds Redis only when a real need appears (ADR-004).

```mermaid
flowchart LR
  CEO((CEO)) -->|HTTPS, session auth| UI[Dashboard<br/>Next.js]
  UI -->|REST + SSE| API[Control plane API<br/>FastAPI]
  API --> DB[(PostgreSQL<br/>tasks, runs, events,<br/>approvals, evidence)]
  W[Execution worker] -->|claim task / lease<br/>agent-scoped token| API
  W -->|git worktree add| WT[[Per-task worktree<br/>branch office/T-123]]
  W -->|spawn, stream, cancel| CC[Claude Code session<br/>specialist subagent]
  CC -->|PreToolUse hook:<br/>gated action?| GATE[Gate client]
  GATE -->|create approval request| API
  CC -->|edits only| WT
  W -->|run test_plan commands,<br/>git diff --name-only| WT
  W -->|events, heartbeat,<br/>evidence, cost| API
```

## 2. Task lifecycle (validated server-side)

```mermaid
stateDiagram-v2
  [*] --> backlog
  backlog --> ready: acceptance criteria present + deps satisfied
  ready --> assigned: owner_agent set (routing)
  assigned --> in_progress: worker claims (lease)
  in_progress --> review: run verified (tests executed, files in scope)
  in_progress --> failed: run failed / timeout / out-of-scope edit
  in_progress --> blocked: approval needed / external blocker
  blocked --> ready: blocker resolved / approval granted
  review --> testing: independent reviewer APPROVE (reviewer != implementer)
  review --> changes_requested: REQUEST_CHANGES + evidence
  changes_requested --> assigned
  testing --> done: QA PASS evidence (+ security PASS if risk>=high)
  testing --> changes_requested: QA FAIL
  failed --> ready: retry (attempts < max_attempts)
  backlog --> cancelled
  ready --> cancelled
  blocked --> cancelled
  done --> [*]
  cancelled --> [*]
```

Hard rules enforced in the service layer, never by the UI or the model:
- Every transition writes an `event` row (actor, reason, evidence refs) **in the same DB transaction** as the state change.
- `→ done` requires `review.decision=APPROVE` by an agent other than the implementer, plus `evidence.kind=test_result` with `passed=true` produced by the **worker** (not the model's own claim). Tasks with `risk_level ∈ {high, critical}` also need a security PASS.
- `→ ready` is refused while any dependency isn't `done`.
- A task with `approval_required=true` can't start until a matching approval is `approved`.

Agent status (`idle, assigned, working, review, testing, blocked, failed, completed`) is **derived from runs**. When the last heartbeat is older than 2× the heartbeat interval, the API returns `stale=true`, and the UI shows "unresponsive", never "working".

## 3. Execution flow for one task

```mermaid
sequenceDiagram
  participant W as Worker
  participant API as Control plane
  participant G as git
  participant C as Claude Code (subagent)
  W->>API: POST /runs/claim (lease 10m)
  API-->>W: task contract + run_token (scoped to this run)
  W->>G: worktree add .office/worktrees/T-123 -b office/T-123
  W->>C: start(prompt=contract, cwd=worktree, agent=owner_agent,<br/>allowed_tools, max_budget_usd, wall-clock timeout)
  loop stream
    C-->>W: message / tool_use summaries
    W->>API: POST /runs/{id}/events (redacted) + heartbeat
  end
  C->>API: (hook) gated command, e.g. git push → approval request, denied
  C-->>W: result (cost, usage, duration, is_error)
  W->>G: git diff --name-only base..HEAD → must be ⊆ allowed_paths
  W->>W: run test_plan.commands in worktree → exit codes
  W->>API: POST evidence + complete run → task → review or failed
```

**Never infer success from model text.** The run outcome is computed from: process exit status, `ResultMessage.is_error`, the changed-files check and the worker-executed test exit codes.

## 4. Agent backends (ADR-002)

| Backend | Auth / billing | Pros | Cons |
|---|---|---|---|
| **A. CLI subprocess** `claude -p --output-format stream-json --agent <id> --allowed-tools … --max-budget-usd … --settings …` (flags verified on CLI 2.1.335) | The CEO's existing Claude Code login (subscription) | No extra paid service. Proven working headless in this repo (see `skills-and-plugins.md` §5). Inherits project plugins and skills. | Fewer in-process controls. **No `--max-turns` flag**, so turn caps rely on a worker-enforced wall-clock timeout plus the budget cap. Cancellation by process signal. |
| **B. Claude Agent SDK** (`claude-agent-sdk==0.2.189`) | Typically an Anthropic API key (separately billed). **Whether a subscription login can be used is unverified:** decision D1. | `can_use_tool` callback, typed `ResultMessage` (`total_cost_usd`, `usage`), `interrupt()`, `resume`, `max_budget_usd` | Possible extra cost. Version pinning needed. |

Both sit behind one `AgentBackend` interface (`start / events / cancel / result`), so tests use a **fake backend**, and dry-run mode never calls Claude.

## 5. Isolation

- One git **worktree + branch per task** (`office/<task_id>`). The worker is the only process that merges, via an integration task owned by `devops-engineer`, after review and QA, with CEO approval if the target is protected.
- Edits outside `allowed_paths` fail the run (checked by diff, not trust).
- Max **3 concurrent runs** (config). Two tasks whose `allowed_paths` overlap can't run at once (checked at claim time).
- Claude Code's own sandbox (`sandbox` setting) on by default for runs. Containers per run are a Phase 5 option.

## 6. Data model

```mermaid
erDiagram
  USER ||--o{ APPROVAL : decides
  PROJECT ||--o{ MILESTONE : has
  PROJECT ||--o{ TASK : has
  MILESTONE ||--o{ TASK : groups
  TASK ||--o{ TASK_DEPENDENCY : "depends on"
  TASK ||--o{ RUN : "executed by"
  AGENT ||--o{ RUN : performs
  RUN ||--o{ EVENT : emits
  TASK ||--o{ EVIDENCE : has
  TASK ||--o{ REVIEW : receives
  TASK ||--o{ APPROVAL : requires
  RUN ||--o{ APPROVAL : "requests (gated tool)"
```

| Table | Key columns |
|---|---|
| `users` | id, email, password_hash (argon2id), role (`ceo`, `viewer`), created_at |
| `projects` | id, key (e.g. `OFF`), name, owner, priority, status (`active`, `archived`), health (derived), created_at, archived_at |
| `milestones` | id, project_id, name, due_date, status |
| `tasks` | id (`OFF-12`), project_id, milestone_id, title, objective, context, owner_agent, priority (P0–P3), status, risk_level (low…critical), allowed_paths[], branch, acceptance_criteria[], deliverables[], test_plan {commands[]}, approval_required, blocker, attempts, max_attempts, created/updated/started/completed_at, version (optimistic lock) |
| `task_dependencies` | task_id, depends_on_id (cycle check on insert) |
| `agents` | id (`backend-developer`), department, definition_path, definition_sha256, enabled. Registry of `.claude/agents/*.md`, synced on startup. |
| `runs` | id, task_id, agent_id, backend (`cli`, `sdk`, `fake`), status, session_ref, worktree_path, lease_expires_at, last_heartbeat_at, started_at, ended_at, exit_code, total_cost_usd, usage (json), cancel_requested, trace_id |
| `events` | id (bigserial), ts, trace_id, project_id, task_id, run_id, agent_id, actor (`ceo`, `worker`, `agent:<id>`, `system`), type, payload (json, **redacted**), prev_hash, hash. **Append-only:** DB trigger rejects UPDATE/DELETE. Hash chain makes tampering detectable. |
| `evidence` | id, task_id, run_id, kind (`test_result`, `changed_files`, `review`, `security_report`, `artifact`), produced_by (`worker`, `agent`), passed, summary, data (json), uri |
| `reviews` | id, task_id, reviewer_agent, implementer_agent, decision (`APPROVE`, `REQUEST_CHANGES`), findings (json). CHECK reviewer ≠ implementer. |
| `approvals` | id, kind (`deploy`, `destructive`, `credentials`, `external`, `paid`, `scope`, `risk_acceptance`, `tool_call`), requested_by, task_id, run_id, action, impact, payload_hash, status (`pending`, `approved`, `rejected`, `expired`), decided_by, decided_at, expires_at, single_use |
| `api_tokens` | id, subject (`worker`, `run:<id>`), scopes[], hash, expires_at |

## 7. API contract (v1, JSON, `/api/v1`)

Full OpenAPI is generated by FastAPI in Phase 1 and committed as `docs/openapi.json`. Key endpoints:

| Method & path | Who | Purpose |
|---|---|---|
| `POST /auth/login`, `POST /auth/logout` | CEO | Session cookie (HttpOnly, SameSite=Strict) + CSRF token |
| `GET/POST /projects`, `GET/PATCH /projects/{id}`, `POST /projects/{id}/archive` | CEO | Projects |
| `GET/POST /projects/{id}/milestones` | CEO | Milestones |
| `GET/POST /tasks`, `GET/PATCH /tasks/{id}` | CEO | Filters: project, status, owner, priority |
| `POST /tasks/{id}/transitions` `{to, reason, evidence_ids[]}` | CEO / worker | **Only** way to change status. 409 on an invalid transition, 412 on a version mismatch. |
| `POST /tasks/{id}/dependencies` | CEO | 422 on a cycle |
| `GET /agents`, `GET /agents/{id}` | CEO | Roster with derived status + `stale` |
| `POST /runs/claim` | worker | Lease the next eligible task. Returns the contract + run-scoped token. |
| `POST /runs/{id}/heartbeat`, `POST /runs/{id}/events`, `POST /runs/{id}/complete` | worker (run token) | Execution reporting |
| `POST /runs/{id}/cancel` | CEO | Sets `cancel_requested`. The worker stops the session. |
| `POST /tasks/{id}/evidence`, `POST /tasks/{id}/reviews` | worker | Evidence and review decisions |
| `GET /approvals?status=pending`, `POST /approvals/{id}/decision` `{approve|reject, note}` | CEO only | Approval inbox |
| `POST /approvals` | worker / gate client (run token) | Request approval for a gated action |
| `GET /events?project&task&agent&type&from&to&q` | CEO | Searchable activity/log feed |
| `GET /events/stream` | CEO | SSE (Phase 2b) |
| `GET /reports/project/{id}`, `GET /reports/project/{id}.md` | CEO | Summary + export |
| `GET /healthz`, `GET /readyz` | ops | Liveness/readiness |

Errors use RFC 9457 problem+json. Every response carries `X-Trace-Id`.

## 8. Deployment (local first)

- `docker compose up` brings up `postgres`, `api`, `worker` and `web`, all bound to **127.0.0.1**. There is no public exposure until Phase 5 auth, HTTPS and rate limiting are done, plus CEO approval.
- The worker runs on the host or in a container that has the CEO's Claude Code login and git.
- Backups: `pg_dump` script plus a restore drill (Phase 5).
