# Implementation Status

Legend: NOT_STARTED / IN_PROGRESS / BLOCKED / VERIFIED. **VERIFIED requires linked evidence.**

Last updated: 2026-12-03

## Plugin `ai-office` v0.1.0 (ADR-010)
| Requirement | Status | Evidence (2026-12-03) |
|---|---|---|
| Plugin and marketplace manifests valid | VERIFIED | `claude plugin validate plugins/ai-office`: "Validation passed" (warning: no icon). `claude plugin validate .`: "Validation passed". |
| 20 agents load in Claude Code | VERIFIED | `claude -p --plugin-dir plugins/ai-office` listed all 20 `ai-office:*` subagents. |
| Skills load | VERIFIED | Same run listed `office`, `office-review`, `office-status`. `office-ship` is user-only by design (`disable-model-invocation`). |
| Safety hook: blocks / asks / allows | VERIFIED | `python3 -m unittest discover -s plugins/ai-office/tests`: 6 tests OK. Live: with `Bash(git push:*)` pre-allowed, the session still got "AI Office gate: CEO approval needed (git push)." |
| v0.2.0: `untangle-codebase` skill (caldoai/skills @ d5b68da, MIT) | VERIFIED | sha256 `b4eb6b51…` matches upstream. `claude --plugin-dir plugins/ai-office plugin details ai-office` lists 5 skills incl. `untangle-codebase`. Validate passed. |
| v0.3.0: `office-dashboard`: live workflow, per-agent activity, CEO messages (ADR-011) | VERIFIED | `python3 -m unittest discover -s plugins/ai-office/tests`: 25 tests OK (board parsing; activity hook lifecycle, redaction, no-op without `.ai-office/`, fail-safe; messages go only to the addressed agent, forwarded via the office when it's idle, delivered once; unsigned or other-project messages ignored; key file 0600; API: 21-member roster, POST accepted with origin+token, rejected for foreign origin, wrong token, wrong type, unknown agent, empty or oversize text; loopback bind; foreign Host 403). **Live:** `claude -p --plugin-dir plugins/ai-office` (2.1.335) with a queued message to documentation-writer: activity.jsonl recorded prompt → dispatch → start → 2 tool calls → stop with report → idle, and the run's output ended with the requested word, so the message arrived. Playwright: desktop dark and light, drawer, compose-and-send, 390px phone; no console errors or horizontal scroll. |
| v0.4.0: strict and lean (ADR-012): question fast path, exact plan with questions, approval lock, size-based routing, per-agent model/effort, `/ai-office:office-models` | VERIFIED | `python3 -m unittest discover -s plugins/ai-office/tests`: 36 tests OK (approval words, lock asks until the CEO says go and relocks on Stop, model text can't unlock, 20 agents with valid model/effort/rules, generator in sync, presets and validation). **Live A/B** (`claude -p --plugin-dir`, the same 2-file site and request): 0.3 cost $1.09 / 103 s, unfinished, chose colours, added a border and a test file; 0.4 asked style, colour and timing, then changed one line as chosen ($0.73 / 34 s). Agent-call override verified: model sonnet, effort high reached the subagent (transcript `claude-sonnet-5-5`, hook effort high). Plain question: 168k tokens, of which about 51k per turn come from other installed plugins (`hi` alone 51.8k). |
| End-to-end run of `/ai-office:office` on a real request | NOT_STARTED | Next: run it on a sample project on the CEO's machine. |
| Standalone app (P1-04..06) | PARKED | Branch `app/milestone-2`: 205 tests passed on SQLite and PostgreSQL 16, ruff and mypy clean. Not merged. |

## Toolchain (Addendum)
| Requirement | Status | Evidence |
|---|---|---|
| Skills/plugins installed from upstream, reviewed, pinned | VERIFIED | `docs/skills-and-plugins.md` §1, `skills-lock.json` |
| No duplicate or conflicting installs; mode policy | VERIFIED | `skills-and-plugins.md` §3, §5 (headless session output) |
| Playwright runs a real test against a local page | VERIFIED | `scripts/verify/playwright-mcp-smoke.mjs` → exit 0 |
| Security Audit skill runs and produces a report | IN_PROGRESS | Validators 34/34 + 31/31 pass. Full audit at P1-12. |
| Every agent has a skill assignment | IN_PROGRESS | Documented (`AGENTS_AND_ROUTING.md`). Agent files at P1-10. |
| Office works with optional skills removed | NOT_STARTED | P5-06 |

## Phase 0
| Requirement | Status | Evidence |
|---|---|---|
| Current-state audit | VERIFIED | `docs/PHASE0_AUDIT.md` |
| Architecture + Mermaid diagrams | IN_PROGRESS | `docs/ARCHITECTURE.md`, awaiting CEO approval (D5) |
| Threat model | IN_PROGRESS | `docs/THREAT_MODEL.md`, awaiting approval |
| Data model + API contract | IN_PROGRESS | `docs/ARCHITECTURE.md` §6–7, awaiting approval |
| Agent roster + routing matrix | IN_PROGRESS | `docs/AGENTS_AND_ROUTING.md`, awaiting approval |
| Phased backlog with deps + AC | IN_PROGRESS | `docs/BACKLOG.md`, awaiting approval |
| Risks, assumptions, decisions | IN_PROGRESS | `docs/RISKS.md`, `docs/DECISIONS.md` |

Phase 0 plan: CEO said "proceed" on 2026-12-03 (taken as approval of D5). D1–D4 still open.

## Phase 1: milestone 1 (P1-01 → P1-03)
| Item | Status | Evidence (2026-12-03) |
|---|---|---|
| P1-01 Backend scaffold (uv, FastAPI, ruff, mypy strict, pytest), deps locked in `backend/uv.lock` | VERIFIED | `ruff check` all passed. `ruff format --check` 12 files ok. `mypy app tests`: no issues in 11 files. |
| P1-01 Compose stack bound to 127.0.0.1, no default password | VERIFIED | `docker compose up`: api ran `upgrade -> 0001`, `/healthz` `{"status":"ok"}`, `/readyz` `{"status":"ready"}` (real PG). Ports `127.0.0.1:8000`, `127.0.0.1:5432`. `compose config` fails without `POSTGRES_PASSWORD`. *(Sandbox note: built on a local CA-trusting base image because of this environment's egress proxy. The committed Dockerfile is unchanged.)* |
| P1-01 CI workflow (`.github/workflows/ci.yml`) | VERIFIED | GitHub Actions run 47053269665 on `6a29e72`: `completed success`. Log: ruff "All checks passed!", "12 files already formatted", mypy "no issues found in 11 source files", pytest "151 passed" (PG service set, so PG tests ran). |
| P1-02 Models + Alembic migration for all 12 tables | VERIFIED | `tests/test_migrations.py`: up/down/up, models==migrations (no drift), DB rejects self-review + invalid status. All on **SQLite and PostgreSQL 16**: 3 PG tests passed, not skipped. |
| P1-03 Task state machine (pure) | VERIFIED | `tests/test_statemachine.py`: all 121 (from, to) pairs + 17 gate-refusal cases + documented-lifecycle equality. Total suite **151 passed**. *Gap:* the optimistic-lock `version` column exists, but the 412-on-conflict behavior is tested with the transitions endpoint in P1-05. |

## Definition of a working system (MASTER_BUILD Part C)
| # | Criterion | Status |
|---|---|---|
| 1 | Project created via UI and API | NOT_STARTED |
| 2 | Tasks created, assigned, moved through valid states | NOT_STARTED |
| 3 | Dependencies prevent premature execution | NOT_STARTED |
| 4 | Agent launched via tested execution adapter | NOT_STARTED |
| 5 | Agent status/heartbeat persist across reloads and restarts | NOT_STARTED |
| 6 | Logs and evidence visible in dashboard | NOT_STARTED |
| 7 | Review/QA gates block completion on failure | NOT_STARTED |
| 8 | Human approval enforced server-side | NOT_STARTED |
| 9 | Parallel tasks isolated (worktrees) | NOT_STARTED |
| 10 | Tests demonstrate 1–9 | NOT_STARTED |
| 11 | AuthN/AuthZ before remote access | NOT_STARTED |
| 12 | Backup and restore tested | NOT_STARTED |
