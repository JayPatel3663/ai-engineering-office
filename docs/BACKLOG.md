# Phased Backlog (Phase 0 proposal)

Each item has dependencies (`deps`) and acceptance criteria (AC). An item is VERIFIED only with evidence in `IMPLEMENTATION_STATUS.md`. Milestones are small. Each one ends with a report of changed files, commands, results, gaps and the next step.

## Phase 0: Audit and plan  (this deliverable)
| ID | Item | deps | AC |
|---|---|---|---|
| P0-01 | Toolchain: skills/plugins installed, reviewed, verified | – | `skills-and-plugins.md` §5 evidence ✔ (done) |
| P0-02 | Audit + architecture, threat model, data model/API, roster, backlog, risks, decisions | P0-01 | Docs committed. **CEO approves.** |

## Phase 1: Core control plane (backend only, no Claude calls)
| ID | Item | deps | AC |
|---|---|---|---|
| P1-01 | Repo scaffold: `backend/` (uv, FastAPI, ruff, mypy, pytest), `docker-compose.yml` (postgres, api) bound to 127.0.0.1, `.env.example`, CI workflow | P0-02 | `docker compose up` → `/healthz` 200. CI runs lint + type + tests green. |
| P1-02 | DB models + Alembic migration for all §6 tables | P1-01 | `alembic upgrade head` on empty PG and SQLite. Downgrade works. |
| P1-03 | Task state machine service (pure) | P1-02 | Table-driven tests for **every** allowed and disallowed transition. Dependency gate. Optimistic lock 412. |
| P1-04 | Auth: CEO login (argon2id), session cookie, CSRF, rate limit. Service tokens with scopes. | P1-02 | Unauth → 401. Missing CSRF → 403. Run token cannot hit CEO-only routes (tests). |
| P1-05 | Projects/milestones/tasks/dependencies CRUD + transitions endpoint | P1-03, P1-04 | API tests: create project → tasks → move through states. Cycle → 422. |
| P1-06 | Append-only event log: trigger + hash chain + `verify-audit` CLI | P1-02 | UPDATE/DELETE rejected (PG). Tamper detected by verify. |
| P1-07 | Approvals: request/decide, single-use, expiry, payload hash. Gate checks in transitions. | P1-04, P1-06 | Gated transition blocked without approval. Approval by run token → 403. |
| P1-08 | Redaction library applied to all event payloads and logs | P1-06 | Fixtures with fake AWS/GitHub/Anthropic tokens and passwords are redacted. |
| P1-09 | Reviews + evidence endpoints. `done` gate (independent review + worker test evidence + security when risk ≥ high). | P1-05, P1-07 | Self-review rejected. `done` without evidence → 409. |
| P1-10 | `.claude/agents/*.md` for 20 roles + registry sync (sha256) | P1-02 | 20 files lint-checked (frontmatter, tools, contracts). `GET /agents` lists 20. |
| P1-11 | Reports endpoint (JSON + Markdown export) | P1-05, P1-09 | Report matches seeded fixture exactly. |
| P1-12 | Security baseline: run `security-audit` skill (full mode) on backend | P1-01…11 | Report in `docs/security/`. Critical/high fixed or recorded in RISKS. |

## Phase 2: Dashboard
| ID | Item | deps | AC |
|---|---|---|---|
| P2-01 | Next.js + TS scaffold, typed API client generated from OpenAPI, login | P1-04 | Playwright: login/logout. Unauth redirect. |
| P2-02 | Overview cards + project list/health | P2-01, P1-11 | Numbers equal API. Empty/loading/error states screenshotted. |
| P2-03 | Task board by state + task detail (history, evidence, reviews) | P2-01 | Playwright: create task → transition → visible after reload. |
| P2-04 | Agent roster + detail (runs, redacted activity, **stale** badge) | P2-01 | A stale heartbeat fixture shows "unresponsive". |
| P2-05 | Activity/log feed with filters | P2-01, P1-06 | Filter by project/task/agent/type/date (tests). |
| P2-06 | Approval inbox (approve/reject with impact) | P2-01, P1-07 | Decision recorded. Event emitted. CSRF enforced. |
| P2-07 | Reports page + export | P2-02 | Markdown download equals API. |
| P2-08 | SSE live updates (after event model frozen) | P2-05 | New event appears without reload. Reconnect works. |
| P2-09 | Demo seed clearly labeled `demo=true` (badge in UI) | P2-02 | No unlabeled seed data shown. |
| P2-10 | Design pass: ui-ux-pro-max + impeccable critique, a11y checks | P2-02…07 | 0 impeccable high findings. Axe has no serious violations. |

## Phase 3: Execution adapter
| ID | Item | deps | AC |
|---|---|---|---|
| P3-01 | `AgentBackend` interface + **fake** backend + dry-run mode | P1-09 | Full lifecycle test with fake backend, no Claude calls. |
| P3-02 | Worker: claim with lease (`SKIP LOCKED`), heartbeat, timeout, retry, cancellation, restart recovery | P3-01 | Concurrent claim → single winner. Kill worker → lease expiry → task recovers. |
| P3-03 | Worktree manager + diff-scope check + cleanup after artifacts saved | P3-02 | Out-of-scope edit → run failed. Artifacts persisted before cleanup. |
| P3-04 | Gate hook (PreToolUse) → approval request + deny. Settings injected from outside worktree. | P1-07, P3-03 | `git push` attempt → pending approval, command not run. Editing `.claude/` fails run. |
| P3-05 | CLI backend (`claude -p --output-format stream-json`), pinned CLI version, event mapping | P3-04, **D1** | One **CEO-approved** real test task completes with evidence. Cost recorded. |
| P3-06 | Budget caps (per run, per day) + concurrency limit 3 | P3-05 | Cap exceeded → claim refused + approval requested. |
| P3-07 | (optional) SDK backend `claude-agent-sdk==0.2.189` | P3-05, D1 | Same lifecycle test as P3-05 passes. |

## Phase 4: Engineering workflow
| ID | Item | deps | AC |
|---|---|---|---|
| P4-01 | Task templates per routing matrix (auto-creates review/QA/security follow-up tasks) | P3-05 | "API/backend" template creates impl → review → QA chain with deps. |
| P4-02 | Review gate: code-reviewer run produces structured APPROVE/REQUEST_CHANGES | P4-01 | REQUEST_CHANGES returns the task to the developer with evidence. |
| P4-03 | QA gate: qa-engineer run + worker-executed tests | P4-01 | Failing test blocks `done`. |
| P4-04 | Traceability: requirement → task → commit/branch → tests → release | P4-02, P4-03 | Report shows the chain for a sample feature. |
| P4-05 | CI: lint, types, tests, gitleaks, dependency audit (pip-audit, npm audit) | P1-01 | CI fails on a planted secret. |
| P4-06 | Optional GitHub integration (least-privilege token, PR creation **gated**) | P4-04, **D3** | PR opened only after approval. |

## Phase 5: Hardening
| ID | Item | deps | AC |
|---|---|---|---|
| P5-01 | Full security audit (Cloudflare security-audit) + independent verification of findings | all | Findings report. Critical/high resolved or CEO-accepted in writing. |
| P5-02 | Backup/restore scripts + **tested** restore drill | P1-02 | Restore into a fresh DB, row counts and audit hash chain verified. |
| P5-03 | Remote-access readiness: HTTPS (reverse proxy), TOTP, rate limits, headers | P1-04 | Only if the CEO requests remote access. Pen-test checklist passed. |
| P5-04 | Load test (k6/locust) on API + event feed | P2-08 | p95 targets recorded. |
| P5-05 | Runbooks: start/stop, incident, rotate secrets, update plugins, restore | P5-02 | Dry-run of each runbook recorded. |
| P5-06 | "Optional skills disabled" resilience test | P3-05 | Office works with caveman/cloudflare/ui-ux/impeccable disabled. |

**Production deployment remains disabled by default in all phases.**
