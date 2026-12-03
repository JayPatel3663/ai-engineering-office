# Threat Model (Phase 0)

Method: assets → trust boundaries → STRIDE threats → controls → verification test. Every control is linked to the backlog item that implements it (`BACKLOG.md`). Status: **PROPOSED**, nothing implemented yet.

## Assets

1. **CEO approval authority.** A forged approval equals an unauthorized deploy, data deletion or spend.
2. **Host machine and repos.** Agents run code on the CEO's machine.
3. **Credentials:** the Claude login/API key, the GitHub token, future Cloudflare tokens, the DB password.
4. **Audit trail integrity.** Events must show what really happened.
5. **Client project source code and data.**
6. **Budget:** Claude usage and cost.

## Trust boundaries

```mermaid
flowchart TB
  subgraph Trusted
    CEO[CEO browser session]
    API[Control plane API + DB]
  end
  subgraph Semi-trusted
    W[Worker process]
  end
  subgraph Untrusted
    M[Model output / agent tool calls]
    R[Repo contents, issues, web pages, tool output]
    P[Third-party plugins / skills]
  end
  CEO -- session + CSRF --> API
  W -- run-scoped token --> API
  M -- runs inside worktree --> W
  R -- read by --> M
  P -- loaded into --> M
```

## Threats and controls

| # | STRIDE | Threat | Control | Verified by (test) | Backlog |
|---|---|---|---|---|---|
| T1 | Elevation | A **prompt injection** in repo, issue or web content makes an agent run a destructive or external command | PreToolUse gate hook: deny-by-default for gated patterns (`git push`, deploys, `rm -r`, `DROP`/`TRUNCATE`, `curl … | sh`, package publish, cloud CLIs). These create an approval request and are **denied**, never auto-run. gstack destructive guard as a second layer. `allowed_tools` per role. Reviewers and auditors are read-only. | `test_gate_hook_denies_push`, `test_injection_fixture_cannot_push` | P3-04, P3-05 |
| T2 | Spoofing | An agent or model forges an approval or marks its own task done | Approvals decided only via `POST /approvals/{id}/decision` with a **CEO session**. Run tokens lack the `approvals:decide` scope. `review.reviewer ≠ implementer` CHECK constraint. `done` needs worker-produced evidence. | `test_run_token_cannot_decide_approval`, `test_self_review_rejected`, `test_done_requires_worker_evidence` | P1-05, P1-07 |
| T3 | Tampering | Events or audit rows are edited after the fact | DB trigger blocks UPDATE/DELETE on `events`. Hash chain (`prev_hash`, `hash`) plus a `verify-audit` command. | `test_event_update_rejected`, `test_hash_chain_detects_edit` | P1-06 |
| T4 | Info disclosure | Secrets end up in prompts, logs, events or reports | Secrets only in env or `.env` (gitignored, `.env.example` committed). Redaction filter on every event payload (key names + token regexes + entropy). Task contracts are built from an allowlist of fields. gitleaks in CI. | `test_redaction_*` fixtures with fake tokens | P1-08, P4-05 |
| T5 | Elevation | An agent edits files outside its task scope, or escapes the worktree | Worktree per task. Post-run `git diff --name-only` ⊆ `allowed_paths`, else the run fails. Claude Code sandbox on. No `--add-dir` beyond the worktree. | `test_out_of_scope_edit_fails_run` | P3-03 |
| T6 | Spoofing / CSRF | A remote party drives the dashboard API | Bind to 127.0.0.1 by default. Argon2id login, HttpOnly + SameSite=Strict cookie, CSRF token on mutations, login rate limit. No CORS wildcard. Remote access only after Phase 5 (HTTPS + auth + rate limits + CEO approval). | `test_mutation_requires_csrf`, `test_unauthenticated_401` | P1-04, P5-03 |
| T7 | DoS / cost | A runaway agent loop burns the budget | `max_budget_usd` per run. Wall-clock timeout. Max 3 concurrent runs. `max_attempts` per task. Daily budget cap → new runs are blocked and an approval is required. | `test_budget_cap_blocks_claim`, fake-backend timeout test | P3-06 |
| T8 | Repudiation | Who approved what is unclear | Approval rows hold decided_by, decided_at, payload_hash (exactly what was approved), single_use and expiry. Event emitted. | `test_approval_payload_hash_mismatch_rejected` | P1-07 |
| T9 | Supply chain | A malicious plugin or skill update | Pinned refs and commits, recorded hashes (`skills-lock.json`), review-before-bump procedure (`skills-and-plugins.md` §6). Telemetry off. Office works with optional skills disabled. | `skills-and-plugins.md` §5. Dependency scan in CI. | P4-05, P5-01 |
| T10 | Info disclosure | Code is sent to third parties by tools | gstack `codex_reviews disabled`. Impeccable/gstack/skills telemetry off. Cloudflare MCP not connected. New egress needs approval (`kind=external`). | Config assertions test | P0 (done), P4-05 |
| T11 | Tampering | Stale or duplicate workers double-run a task | Lease with expiry plus `SKIP LOCKED` claim. Optimistic `version` on tasks. Lease expiry → run marked `failed(lease_lost)`, task back to `ready`. | `test_concurrent_claim_single_winner`, `test_lease_expiry_recovers` | P3-02 |
| T12 | Elevation | The gate hook itself is disabled by an agent editing settings | Gate settings are passed via `--settings` from a path **outside** the worktree, and `.claude/` is in the worker's deny-edit list. The diff check fails any run that touches `.claude/**` unless the task explicitly allows it. | `test_edit_claude_dir_fails_run` | P3-04 |

## Residual risks (accepted until stated phase)

- The Claude Code sandbox is not a hard security boundary on every OS. Container-per-run is in Phase 5.
- Pattern-based command gating can be evaded by obfuscation. Mitigated by worktree scope, the diff check, no credentials in the worker env for production, and human review before merge.
- The CEO account is a single point of compromise. TOTP 2FA is a Phase 5 item.
