# Phase 0: Current-State Audit (2026-12-03)

## 1. Repository

| Item | Found | Assessment |
|---|---|---|
| Application code (backend, frontend, worker) | **None** | Greenfield. Nothing to preserve or migrate. |
| `MASTER_BUILD.md` | Present (CEO's spec) | Source of requirements |
| `CLAUDE.md`, `README` | Absent | `CLAUDE.md` gets created in P1-01 (project rules, gate policy, mode policy) |
| `.claude/agents/` | Absent | 20 agent definitions in P1-10 |
| `.claude/settings.json` | Project plugins, pinned marketplaces, `enabledMcpjsonServers: [playwright]` | Good. Least privilege. |
| `.claude/skills/` | security-audit, code-simplification, code-review-and-quality, ui-ux-pro-max (hash-locked) | Good |
| `.mcp.json` | Playwright MCP 0.0.86 | Good |
| Git | Local repo, 5 commits, **no remote** | Risk R2. Needs a GitHub repo (D2). |
| Unsafe items | None found. No secrets, no exposed ports, no CI. | – |

## 2. Claude Code environment

| Item | Found |
|---|---|
| Claude Code | 2.1.335 (cloud container). Headless `claude -p` works. |
| Agent SDK | `claude-agent-sdk` 0.2.189 available on PyPI (bundles CLI 2.1.332). API verified from package source: `query`, `ClaudeSDKClient` (`interrupt`, `stop_task`, `receive_response`), `ClaudeAgentOptions` (`cwd`, `allowed_tools`, `permission_mode`, `can_use_tool`, `hooks`, `agents`, `max_turns`, `max_budget_usd`, `sandbox`, `resume`…), `ResultMessage` (`total_cost_usd`, `usage`, `duration_ms`, `is_error`, `session_id`). |
| CLI flags for backend A | `--output-format stream-json`, `--agent`, `--agents`, `--allowed-tools`, `--disallowed-tools`, `--max-budget-usd`, `--settings`, `--setting-sources`, `--permission-mode`, `--session-id`, `--resume` verified. **No `--max-turns`.** |
| Runtimes | Python 3.13, Node 22.23, Bun 1.4.4, Playwright 1.63 + Chromium |
| Account-synced plugins | ~20 claude.ai-synced plugins (SEO, social, sales, finance…) | Mostly unrelated to engineering. They add skill-listing tokens to every session. Consider disabling the unused ones in claude.ai settings (not changeable from this repo). |
| MCP connectors | Many account connectors fail here (network-blocked). None needed for Phase 1. | – |

## 3. Toolchain (Addendum): complete

All priority tools installed, reviewed and verified. See `skills-and-plugins.md`. Summary:

| Tool | Status |
|---|---|
| Superpowers 7.0.2 | ✔ pre-existing, not duplicated |
| Ponytail v5.3.3 | ✔ active, Full |
| Caveman v5.1.0 | ✔ active, base level (CEO choice) |
| Cloudflare Security Audit | ✔ validators pass. Full audit at P1-12. |
| Cloudflare Skills 1.0.4 | ✔ installed, MCP not connected (needs CEO-approved login) |
| Code Simplification / Code Review and Quality | ✔ |
| UI UX Pro Max v2.15.0 | ✔ (core skill only) |
| Playwright MCP 0.0.86 | ✔ real browser test passed |
| Impeccable 4.13.1 | ✔ telemetry off, hook detected 5 planted issues |
| gstack v1.106.5.0 | ✔ Core-10, telemetry/update/Codex off. Browser bootstrap failed here (R9). |

## 4. What exists vs. what the spec requires

| Spec capability | Exists? |
|---|---|
| Subagent definitions (20) | No (P1-10) |
| Control plane (projects, tasks, agents, workflows, approvals, audit, logs, reports) | No (Phase 1) |
| Dashboard | No (Phase 2) |
| Execution adapter / orchestration | No (Phase 3) |
| Review/QA/security gates | No (Phases 1, 4) |

Per MASTER_BUILD Part C, **nothing beyond the toolchain should be called working yet.**

## 5. Plan documents

- `ARCHITECTURE.md`: target architecture, Mermaid diagrams, state machine, data model, API contract
- `THREAT_MODEL.md`: assets, trust boundaries, STRIDE threats → controls → tests
- `AGENTS_AND_ROUTING.md`: 20 roles, tools, skills, contracts, routing matrix
- `BACKLOG.md`: Phases 1–5 with dependencies and acceptance criteria
- `DECISIONS.md`: ADRs, assumptions, **decisions D1–D5 needed from the CEO**
- `RISKS.md`: open risks
- `IMPLEMENTATION_STATUS.md`: requirement tracker
