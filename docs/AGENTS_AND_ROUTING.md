# Agent Roster and Routing (Phase 0)

The 20 roles from MASTER_BUILD.md. Definitions will live in `.claude/agents/<id>.md` (Phase 1, P1-10). **A definition is not a running worker:** an agent "runs" only when the execution plane starts a `run` for a task.

Tool classes (least privilege):
- **RO** = Read, Glob, Grep (+ read-only Bash such as `git diff` and `git log` via allowlist)
- **RW** = RO + Edit, Write + Bash limited to the project's build and test commands
- **WEB** = WebSearch/WebFetch (research only, output treated as untrusted)

Nobody gets deploy, push or credential tools. Those are gated approvals only.

| # | Agent | Dept | Tools | Skills (see `skills-and-plugins.md` §4) | Responsibilities | Explicitly NOT |
|---|---|---|---|---|---|---|
| 1 | operations-director | Mgmt | RO | superpowers:writing-plans, dispatching-parallel-agents, ponytail | Single routing authority. Picks agents per routing matrix. Escalates to the CEO. | Writing code, approving releases |
| 2 | project-manager | Mgmt | RO | superpowers:writing-plans | Task breakdown, deps, owners, status reports | Changing scope without CEO |
| 3 | product-manager | Product | RO, WEB | superpowers:brainstorming, gstack:office-hours, plan-ceo-review | Problem framing, PRD, priorities | Technical design |
| 4 | business-analyst | Product | RO | superpowers:brainstorming | Testable acceptance criteria, edge cases | Implementation |
| 5 | solution-architect | Arch | RO | ponytail ultra, engineering:architecture, gstack:plan-eng-review | ADRs, API contracts, module boundaries | Implementing dependents before contract is approved |
| 6 | database-architect | Arch | RO | ponytail ultra | Schema, migrations plan, backup impact | Running migrations on real data |
| 7 | technical-researcher | Arch | RO, WEB | (none) | Verified vendor/API facts with sources | Installing anything |
| 8 | frontend-developer | Dev | RW | ui-ux-pro-max, impeccable, Playwright MCP, superpowers:test-driven-development | UI in owned paths + tests | Backend, merging |
| 9 | backend-developer | Dev | RW | superpowers:test-driven-development, code-simplification | API/services in owned paths + tests | Schema design, merging |
| 10 | database-developer | Dev | RW | superpowers:test-driven-development | Migrations + repo layer per approved schema | Destructive data ops (gated) |
| 11 | integration-engineer | Dev | RW, WEB | superpowers:test-driven-development | Third-party clients, contract tests with fakes | Using real credentials (gated) |
| 12 | code-simplifier | Quality | RW | code-simplification | Behavior-preserving simplification, re-run tests | Feature changes |
| 13 | code-reviewer | Quality | RO | ponytail-review, code-review-and-quality, gstack:review | APPROVE / REQUEST_CHANGES with file:line evidence | Reviewing own code, editing |
| 14 | qa-engineer | Quality | RO + test commands | superpowers:test-driven-development, verification-before-completion, Playwright MCP | Runs acceptance + regression, records real results | Fixing code |
| 15 | security-auditor | Quality | RO | security-audit (Cloudflare), code-review-and-quality security checklist | Severity-ranked, validated findings | Accepting risk (CEO only) |
| 16 | performance-engineer | Quality | RO + bench commands | code-review-and-quality perf checklist | Measured perf findings | Unmeasured claims |
| 17 | devops-engineer | Ops | RW (infra paths) | cloudflare:* (if chosen), superpowers:finishing-a-development-branch | Compose, CI, integration merge of reviewed branches | Production deploy (gated) |
| 18 | release-manager | Ops | RO | gstack:gstack-ship **(prepare only)** | Release checklist, notes, rollback plan, approval request | Deploying or pushing without approval |
| 19 | documentation-writer | Docs | RW (`docs/**`, `README*`) | engineering:documentation | Docs in sync with code | Code |
| 20 | support-engineer | Ops | RO | superpowers:systematic-debugging | Repro steps, triage, bug tasks | Fixes |

## Contracts every agent definition will contain

- **Input contract:** task_id, objective, context, allowed_paths, acceptance_criteria, test_plan, risk_level, the upstream artifacts it depends on.
- **Output contract** (JSON block at the end of the final message, parsed by the worker): `{status: done|blocked|failed, changed_files[], commands_run[{cmd, exit_code}], summary, open_questions[], blockers[]}`. The worker **re-verifies** changed_files and commands and never trusts them on their own.
- **Escalation:** blocked → set blocker + `open_questions`. Gated action → approval request. Scope change → operations-director → CEO.
- **Definition of done:** the role-specific checklist plus "no approval of own work".

## Routing matrix (applied by operations-director; encoded as templates in P4-01)

| Request type | Sequence |
|---|---|
| New product | product-manager → business-analyst → solution-architect (+database-architect) → project-manager |
| Website/UI | frontend-developer → code-reviewer → qa-engineer |
| API/backend | backend-developer → code-reviewer → qa-engineer |
| Database change | database-architect → database-developer → code-reviewer → qa-engineer (+CEO approval if destructive) |
| Third-party integration | technical-researcher ∥ integration-engineer → security-auditor → code-reviewer → qa-engineer |
| Bug fix | support-engineer → qa-engineer (repro test) → developer → code-reviewer → qa-engineer |
| Security-sensitive (risk ≥ high) | … → security-auditor before `done` |
| Performance issue | performance-engineer → developer → qa-engineer |
| Release | qa-engineer + security-auditor → release-manager → **CEO approval** |

Parallelism: only tasks with disjoint `allowed_paths` and no dependency path between them run concurrently (max 3).
