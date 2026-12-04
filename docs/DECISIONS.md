# Decisions and Assumptions

## ADRs (proposed in Phase 0, take effect on CEO approval)

| ADR | Decision | Why | Alternatives rejected |
|---|---|---|---|
| ADR-001 | Separate control plane (FastAPI + Postgres) from execution plane (worker). The dashboard reads only from the API. | The spec requires that the dashboard never invents status and that state survives restarts | Chat-driven status (spec forbids), file-based state |
| ADR-002 | One `AgentBackend` interface. **Default backend = Claude Code CLI subprocess** under the CEO's existing login. Agent SDK optional. | Runs on the existing subscription with no paid extras (budget rule). Proven headless here. The SDK may need a billed API key (D1). | SDK-only (possible extra cost); Managed Agents (paid, hosted elsewhere, project code leaves the machine) |
| ADR-003 | PostgreSQL in Compose; SQLite only for unit tests and quick local dev | Spec. `SKIP LOCKED` + triggers need PG. | SQLite everywhere |
| ADR-004 | **No Redis** until a measured need | DB lease queue is enough at ≤3 concurrent runs. Fewer moving parts. | Redis/Celery from day one |
| ADR-005 | Git worktree per task + diff-scope enforcement + Claude Code sandbox. Containers later. | Cheap, fast, auditable isolation now. Spec allows worktrees. | Container-per-run immediately (heavier, Phase 5) |
| ADR-006 | Gated actions: deny-by-default via PreToolUse hook → approval request. Never "ask and wait inside the agent". | Headless sessions can't prompt. Deny-and-resume is safe and auditable. | Interactive permission prompts |
| ADR-007 | Success computed by the worker (exit codes, diff, tests), never parsed from model prose | Spec: "never infer success from a model statement" | Trusting the agent's report |
| ADR-008 | Local-only (127.0.0.1) until Phase 5 hardening + CEO approval | Spec security section | Exposed dev server |
| ADR-009 | Default communication: Ponytail Full + Caveman (base level). Stop caveman for specs, ADRs, security and audit docs. | CEO override 2026-12-03 for token savings | Caveman off (spec default) |

## ADR-010: Deliver the office as a Claude Code plugin first (2026-12-03, CEO decision)

**Context.** The CEO chose to use the office as a plugin inside Claude Code, as soon as possible.

**Decision.** Ship `plugins/ai-office`, installable through the repo's marketplace (`.claude-plugin/marketplace.json`). It contains 20 agents, four skills (`office`, `office-status`, `office-review`, `office-ship`), a markdown task board in `.ai-office/`, and a PreToolUse hook (`hooks/gate.py`) that blocks or asks before risky commands. The standalone control plane (Phase 1 milestone 2: auth, task API, event log) is parked on branch `app/milestone-2`. It is unmerged and resumable.

**Consequences.**
- Runs on the CEO's subscription with no server.
- The gates are instructions Claude follows, plus a pattern-matching hook. They are not server-enforced. A determined workaround, such as a script that pushes, can get past the hook.
- No dashboard and no database history. The app branch covers those if they are needed later.

## ADR-011: Local dashboard with live agent activity and CEO messages (2026-12-03, CEO request)

**Decision.** Add `/ai-office:office-dashboard`, a stdlib Python server on 127.0.0.1. A second hook (`hooks/activity.py`, on PreToolUse, PostToolUse, SubagentStart/Stop, UserPromptSubmit and Stop) records one redacted line per action to `.ai-office/activity.jsonl`. It also delivers the CEO's dashboard messages as `additionalContext`, to the addressed agent's next tool call or to the office.

**Why.** The CEO wants to watch each agent's work and steer it without leaving the browser. Hooks are the only supported way to see subagent activity and inject context from outside the chat. A live run (claude 2.1.335) confirmed that `agent_type`/`agent_id` appear on subagent tool events and that PostToolUse/UserPromptSubmit context reaches the model.

**Consequences.**
- The dashboard is no longer read-only. It appends to `.ai-office/inbox.jsonl`, behind a Host check, an Origin check and a per-run token.
- Messages are HMAC-signed with a key in `~/.claude/ai-office/inbox.key` (0600) and bound to the project path. The hook delivers only verified messages from the last 7 days, so a committed inbox in a cloned repo is ignored.
- Activity is local, redacted text. It is not proof of work. The gates still need recorded commands and exit codes.
- Delivery happens at the next tool call or prompt. A session that is idle gets the message when the CEO next types.

## ADR-012: Strict and lean by default (2026-12-04, CEO request)

**Context.** The CEO reported three problems:
- High token use and slow answers.
- Assumptions made instead of questions. Asked for "remove shadow, add spotlight", the office picked a yellow glow itself.
- Edits made without approval.

**Decision.**
- The orchestrator answers plain questions directly. For changes it writes an exact plan, turns every unspecified choice into a question, and sizes the work. Small jobs are done directly, medium ones by one developer and one reviewer, and only large or risky jobs get the full team.
- Agents are generated from one table (`tools/build_agents.py`). They share strict rules (do only the brief, return `needs_decision` instead of choosing, cite evidence) and a short report format, and they no longer pull in design or process skills.
- Each agent has a default `model` and `effort`. `/ai-office:office-models` writes per-project overrides, which the orchestrator passes in each Agent call.
- **Approval lock:** in an office project, `gate.py` asks before edits outside `.ai-office/` until the CEO's own prompt contains an approval word. `UserPromptSubmit` sets the approval and `Stop` clears it.

**Evidence.** On the same request in a test project, 0.3 cost $1.09 and took 103 s without finishing; it chose its own colours and added a border and a test file. 0.4 cost $0.73 and took 34 s to finish, asked about style, colour and timing, and changed exactly one line as chosen.

**Consequences.**
- One extra round trip (plan, then "go") for every change. That's the intent.
- The lock only covers Edit/Write/MultiEdit/NotebookEdit. A shell command that writes a file isn't caught (R10).
- Most of the remaining per-message cost comes from other installed plugins (about 51k tokens in the measured setup), which the CEO controls. The README says so.

## Assumptions (change if wrong)

- A1. Single human user (the CEO). RBAC has `ceo` and `viewer` roles, extensible later.
- A2. The Office runs on the CEO's own computer (Claude Desktop/Code installed, Docker available; Windows via WSL2). This cloud container is only for building it.
- A3. Model: the worker uses Claude Code's default model unless the task template sets one. Cost is recorded from the CLI's result message.
- A4. The first real project the Office builds is the Office itself (dogfooding), starting Phase 3.
- A5. Python 3.12+, Node 22 LTS. Exact dependency versions pinned in lockfiles at implementation time.

## Decisions needed from the CEO

| ID | Question | Recommendation |
|---|---|---|
| **D1** | Agent runs on your **Claude subscription login** (CLI backend, no extra cost) or a **separately billed API key** (Agent SDK)? | **Decided 2026-12-03: subscription.** The plugin runs inside the CEO's own Claude Code. |
| **D2** | Where should the code live? This cloud container is temporary, so it needs a GitHub repo to push to. | Create an empty private repo (e.g. `ai-engineering-office`) and give me its name |
| **D3** | GitHub integration in Phase 4 (PRs from agents, gated)? | Yes, with a fine-grained token scoped to the one repo. Later. |
| **D4** | Will client projects deploy to Cloudflare? (decides whether cloudflare:* skills get assigned and connected) | Decide per project. Keep the plugin, stay unconnected. |
| **D5** | Approve this Phase 0 plan and start **Phase 1, milestone 1** (P1-01 → P1-03)? | Yes |
