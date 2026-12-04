# Open Risks

| ID | Risk | Likelihood | Impact | Mitigation | Owner | Status |
|---|---|---|---|---|---|---|
| R1 | Agent SDK may require a separately billed API key, against the "no extra paid services" rule | Med | Med | ADR-002: CLI backend on the subscription is the default. SDK optional (D1). | CTO | Open |
| R2 | **Work is lost** when this cloud container is reclaimed. The repo is local-only. | High | High | Push to a GitHub repo (D2) | CEO | **Open, urgent** |
| R3 | Prompt injection drives destructive or external actions | Med | High | THREAT_MODEL T1/T12: gate hook, worktree scope, read-only reviewers | CTO | Open (P3-04) |
| R4 | Runaway cost or loops | Med | Med | Per-run and daily budget caps, timeout, concurrency 3 (P3-06) | CTO | Open |
| R5 | CLI output format (`stream-json`) changes between Claude Code versions | Med | Med | Pin the CLI version in the worker. Contract test on the event parser. Upgrade procedure. | devops | Open |
| R6 | Concurrent agents conflict on the same files | Med | Med | Disjoint `allowed_paths` at claim, worktrees, single integration owner | CTO | Open |
| R7 | Too many always-on plugins cost context tokens (Cloudflare ~2.3k, Caveman ~2k, Ponytail ~0.6k per session) | High | Low | Measure with `/caveman-stats`. Disable unused ones per `skills-and-plugins.md` §6. | CTO | Open |
| R8 | Plugin or skill supply-chain compromise on update | Low | High | Pins, hashes, review-before-bump, telemetry off | CTO | Mitigated |
| R9 | gstack's browser bootstrap failed in this cloud container, so `/qa` and `/browse` can't drive a browser here | High | Low | Use Playwright MCP. Re-run gstack setup on the CEO machine. | devops | Open |
| R11 | Dashboard message used to inject instructions into agents | Low | High | Signed with a key outside the project, bound to the project path, 127.0.0.1 only, Host/Origin/token checks (ADR-011). Anyone who can write files as the CEO's user is out of scope. | security | Mitigated |
| R12 | Activity log leaks a secret from a command line | Med | Med | Redaction of common token/password/key forms, 160-char cap, git-ignored file. Redaction is best-effort. | security | Mitigated |
| R13 | Approval word detection misreads a reply ("yes, but…" unlocks edits) | Med | Low | Negation check, 300-char limit, the orchestrator still re-plans on new requirements, the lock resets every turn | CTO | Accepted |
| R10 | Pattern-based command gating (and the approval lock) can be bypassed by obfuscation or shell writes | Med | High | Defense in depth: scope diff, no prod credentials in the worker env, human review before merge, containers in Phase 5 | security | Accepted until Phase 5 |
