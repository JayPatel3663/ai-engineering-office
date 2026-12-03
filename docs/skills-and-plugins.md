# Skills and Plugins Register

Required by MASTER_BUILD.md, Addendum §4.9 and §6. This file records what is installed, where it comes from, what it can do, and the evidence that it works.

- **Install date:** 2026-12-03
- **Approved by:** CEO (request: "find and install all the plugins or whatever is required")
- **Claude Code version tested:** 2.1.335
- **Install scope:** **project**, declared in `.claude/settings.json`, `.mcp.json` and `.claude/skills/`. It is committed, so it applies to anyone who opens this repo, and nothing is installed user-wide.

## 1. Installed

| Tool | Upstream | Version / pin | Type | Hooks | Network / data egress | License |
|---|---|---|---|---|---|---|
| Superpowers | obra/superpowers (claude.ai synced) | 7.0.2 | plugin (pre-existing) | SessionStart | none observed | MIT |
| Ponytail | https://github.com/DietrichGebert/ponytail | tag `v5.3.3` (commit 7801d06) | plugin | SessionStart, SubagentStart, UserPromptSubmit; local `git ls-files`; writes mode flags under `~/.claude` and a ledger CSV under `~/.config/ponytail/band/` | **None.** The optional webhook is left **unset**, `sendNames=false`. | MIT |
| Caveman (optional) | https://github.com/JuliusBrussee/caveman | tag `v5.1.0` (commit 35c0b30) | plugin | SessionStart, SubagentStart, UserPromptSubmit, SessionEnd (local stats); patches only its own `agents/cavecrew-*.md` when `CAVECREW_*_MODEL` env vars are set | **None.** No network calls in the hook code. Only *suggests* a statusLine and never writes `settings.json`. | Apache-2.0 |
| Cloudflare Skills | https://github.com/cloudflare/skills | `ref` = commit `47dfc2ce969bf62acf8bc231198ade4bb02712e0` (plugin 1.0.4) | plugin + remote MCP | none | MCP server `https://mcp.cloudflare.com/mcp` (OAuth). **Not connected:** it needs a Cloudflare login (CEO approval gate) and its host is blocked in the cloud container. | Apache-2.0 |
| Cloudflare Security Audit | https://github.com/cloudflare/security-audit-skill | commit `c1c8a8c` | skill (`.claude/skills/security-audit`) | none | none (local `.cjs` validators only) | MIT |
| Code Simplification | https://github.com/addyosmani/agent-skills | commit `57d90c8` | skill | none | none | MIT |
| Code Review and Quality | https://github.com/addyosmani/agent-skills | commit `57d90c8` | skill | none | none | MIT |
| UI UX Pro Max | https://github.com/nextlevelbuilder/ui-ux-pro-max-skill | commit `9ef93c0` (v2.15.0) | skill, **only** `ui-ux-pro-max` of the 7 the plugin bundles | none | none by default (`fetch-background.py` only builds Pexels search URLs) | MIT |
| Impeccable | https://github.com/pbakaus/impeccable | tag `skill-v4.13.1` (commit 1fa36c1), engine 0.1.35 | plugin (1 skill + 5 agents) | SessionStart, PostToolUse (Edit\|Write), Stop: runs the native engine binary (open-source Rust, `crates/`), downloaded once from GitHub releases into `~/.impeccable/bin/` and **SHA-256 verified against `engine-checksums.txt`** (fails closed) | **Telemetry off** (`.impeccable/config.json`). This also disables the impeccable.style direction catalog fetch and the daily update check. | Apache-2.0 |
| gstack (Garry Tan) | https://github.com/garrytan/gstack | tag `v1.106.5.0` (commit 6749a1b), **user scope** `~/.claude/skills/gstack`: upstream supports only this; reproduce with `scripts/install-gstack.sh` | Core-10 skills (office-hours, autoplan, plan-ceo-review, plan-eng-review, review, qa, gstack-ship, careful, freeze, unfreeze) + gstack-upgrade | Writes 3 hooks into `~/.claude/settings.json` (backup kept): **PreToolUse destructive guard** (local pattern match), Stop skill-contract, Stop timeline. Question-logging hooks skipped (`--no-plan-tune-hooks`). | **telemetry off, update_check false, codex_reviews disabled** (set *before* setup). Team mode not used: it adds a network auto-update hook, which breaks pinning (§4.10). | MIT |
| Playwright MCP (official) | https://github.com/microsoft/playwright-mcp | `@playwright/mcp@0.0.86` (`--headless --isolated`) | project MCP server (`.mcp.json`), enabled explicitly via `enabledMcpjsonServers` | none | Only the URLs the agent navigates to | Apache-2.0 |

Skill pins and content hashes are in `skills-lock.json`. The installed skill files were diffed against the reviewed commits and are byte-identical.

### Install commands actually used

```bash
claude plugin marketplace add "DietrichGebert/ponytail#v5.3.3" --scope project
claude plugin marketplace add "JuliusBrussee/caveman#v5.1.0" --scope project
claude plugin marketplace add cloudflare/skills --scope project   # then ref pinned to commit in settings.json
claude plugin install ponytail@ponytail --scope project
claude plugin install caveman@caveman --scope project
claude plugin install cloudflare@cloudflare --scope project
echo '{"ledger":"true","webhookUrl":"","sendNames":"false"}' | claude plugin configure ponytail@ponytail --values-stdin

# skills CLI pinned; its telemetry (to skills.sh) disabled per Addendum §4.8
export DISABLE_TELEMETRY=1 DO_NOT_TRACK=1
npx -y skills@1.10.0 add cloudflare/security-audit-skill --skill security-audit -a claude-code --copy -y
npx -y skills@1.10.0 add addyosmani/agent-skills --skill code-simplification --skill code-review-and-quality -a claude-code --copy -y
npx -y skills@1.10.0 add nextlevelbuilder/ui-ux-pro-max-skill --skill ui-ux-pro-max -a claude-code --copy -y

claude mcp add playwright --scope project -- npx -y @playwright/mcp@0.0.86 --headless --isolated
```

The spec writes `superpowers@claude-plugins-official`, but Superpowers was already installed (synced from claude.ai, v7.0.2), so it was **not** reinstalled. Installing it again would have created a duplicate.

## 2. Reviewed but not installed

| Tool | Reason | When to revisit |
|---|---|---|
| `lackeyjb/playwright-skill` | Community wrapper. It would duplicate the official Playwright MCP chosen above. | Only if the MCP proves insufficient. |
| Rest of the UI UX Pro Max plugin (banner-design, brand, slides, …) | Not needed. The spec calls for a curated set. | n/a |

## 3. Mode policy (Addendum §3)

- **Ponytail Full is the default communication and engineering mode.** Its SessionStart and SubagentStart hooks apply it to the main session and to subagents. Use `/ponytail ultra` for architecture, DB, security and release decisions, and `/ponytail-review` or `/ponytail-audit` for reviews.
- **Caveman is ON by default at the base `caveman` level** (`.caveman.json` → `"defaultMode": "caveman"`). The CEO overrode the spec's "selective use" default on 2026-12-03 to cut token use. Ponytail governs *what* gets built, and Caveman governs *how terse* the chat replies are. Both were verified active together. The skill's own rules switch to plain prose for security warnings and irreversible actions. Per the spec, say `stop caveman` before writing specs, ADRs, security findings, user docs or audit reports. Don't use `ultracave`/`megacave` by default.
- **Impeccable** hooks run on every Edit/Write but only report on UI files (HTML/CSS/JSX…). They stay silent for backend and docs edits (verified: no output on a docs-only repo).
- **Duplicate to be aware of:** the Anthropic `code-simplifier` plugin (agent) and the addyosmani `code-simplification` skill both exist. The skill is the designated tool, and the agent is a fallback.

## 4. Role → skill assignment (Addendum §5)

The agent definition files in `.claude/agents/` are built in Phase 1. Each one will reference only these skills:

| Agent | Skills |
|---|---|
| operations-director, project-manager | superpowers:writing-plans, superpowers:dispatching-parallel-agents, ponytail (full) |
| product-manager, business-analyst | superpowers:brainstorming |
| solution-architect, database-architect | ponytail (ultra), engineering:architecture |
| technical-researcher | (built-in research tools) |
| frontend-developer | ui-ux-pro-max, impeccable, Playwright MCP, superpowers:test-driven-development |
| backend-developer, database-developer, integration-engineer | superpowers:test-driven-development, code-simplification |
| code-simplifier | code-simplification |
| code-reviewer | ponytail-review, code-review-and-quality, gstack `/review` |
| qa-engineer | superpowers:test-driven-development, Playwright MCP, superpowers:verification-before-completion |
| security-auditor | security-audit (independent verification required) |
| performance-engineer | code-review-and-quality (perf checklist) |
| devops-engineer, release-manager | cloudflare:* (only if Cloudflare is chosen), superpowers:finishing-a-development-branch |
| documentation-writer | engineering:documentation |
| support-engineer | superpowers:systematic-debugging |

## 5. Verification evidence (2026-12-03)

| Acceptance item (§6) | Status | Evidence |
|---|---|---|
| Installed and discoverable | **VERIFIED** | `claude plugin list` shows all 3 plugins enabled at project scope. A headless `claude -p` session in this repo listed every ponytail-*, caveman-*, security-audit, code-simplification, code-review-and-quality, ui-ux-pro-max and cloudflare:wrangler skill, plus the `mcp__playwright__*` tools. |
| Hooks and permissions reviewed | **VERIFIED** | Source review above. Installed Ponytail and Caveman hook code was audited at the installed tags, not just at `main`. |
| No duplicate or conflicting installs | **VERIFIED** | Superpowers not reinstalled. Caveman defaults to off. The same headless session showed `PONYTAIL MODE ACTIVE — level: full` and no Caveman mode. |
| Security Audit can run and produce a report | **PARTIAL** | The skill's own validators pass (`validate-findings.test.cjs` 34/34, `validate-coverage-ledger.test.cjs` 31/31). A full audit has **not** been run because the repo has no application code yet. Run it at Phase 1 baseline. |
| Review and simplification skills invocable | **VERIFIED (discoverable)** | Listed in the headless session. Exercise them on the first real diff in Phase 1. |
| Testing skill runs a real test against a local app | **VERIFIED (against smoke page)** | `scripts/verify/playwright-mcp-smoke.mjs` drives the pinned MCP over JSON-RPC: navigate → snapshot → click → DOM changed. Result: `{"title":true,"heading":true,"clickChangedHeading":true}`, exit 0. Re-run against the dashboard once it exists. |
| Impeccable works | **VERIFIED** | Skill `impeccable:impeccable` discoverable. Engine 0.1.35 sha256 `a11f6e…8334` matches the manifest. PostToolUse hook on a deliberately flawed HTML page reported 5 findings (low-contrast ×2, undersized-ui-text, overused-font, …). |
| gstack works | **VERIFIED (except browser)** | `gstack-doctor`: 11 ok, 0 fail (2 "not configured" = privacy settings we disabled). Core-10 skills discoverable. Destructive guard returned `ask` for `rm -rf /var/lib/postgresql` and allowed `ls -la`. **gstack's own Chromium bootstrap failed in the cloud container**, so `/qa` and `/browse` can't drive a browser here. Use the Playwright MCP, or re-run setup on a machine with network access to its browser download. |
| Caveman + Ponytail both active | **VERIFIED** | Headless session showed `PONYTAIL MODE ACTIVE — level: full` and `CAVEMAN MODE ACTIVE — mode: caveman`. |
| Every agent has a skill assignment | **DOCUMENTED** | §4. Becomes VERIFIED when `.claude/agents/*.md` are created (Phase 1). |
| Office works if optional skills are removed | **NOT_STARTED** | Test after the agents exist: disable caveman, cloudflare and ui-ux-pro-max and re-run the agent smoke tests. |

Re-run the Playwright check:

```bash
python3 -m http.server 8765 --bind 127.0.0.1 --directory scripts/verify &
node scripts/verify/playwright-mcp-smoke.mjs http://127.0.0.1:8765/smoke-page.html
```

## 6. Update and rollback

- **Update:** review the upstream diff between the pinned ref and the new tag or commit, then update the `ref` in `.claude/settings.json` (plugins), re-run `npx skills@<ver> add …` and check `skills-lock.json` (skills), or bump `@playwright/mcp@<ver>` in `.mcp.json`. Re-run §5.
- **Rollback:** `git revert` the commit that changed the pin, then `claude plugin marketplace update <name>`.
- **Disable without uninstalling:** `claude plugin disable <plugin> --scope project`.

## 7. Open items / risks

1. **Cloudflare plugin installed without a decided need.** The spec says install it "if this project will use Cloudflare". It costs about 2.3k always-on tokens per session. Disable it if Cloudflare isn't chosen in Phase 0.
2. **Caveman's ~2k always-on tokens** (skill listings) are overhead. It pays off only if terse replies save more than that per session, which is likely over long sessions. Check with `/caveman-stats`.
6. **gstack overlaps** with Superpowers (planning), Ponytail-review and code-review-and-quality (review), and Playwright (QA). Routing rule: gstack `/plan-eng-review` and `/plan-ceo-review` for plan challenges, gstack `/review` as an *extra* review lens, never the only gate. gstack `/gstack-ship` must **not** be used to push or deploy without CEO approval (release gate).
7. **gstack is user-scoped**, so it is not committed in this repo. Each machine runs `scripts/install-gstack.sh`.
8. **Impeccable telemetry is off**, so new designs won't get impeccable.style catalog directions. Re-enable only with CEO approval (`"telemetry": true`).
3. **Unverified:** whether Claude Code honours a commit SHA as the marketplace `ref` on a *fresh* clone. The copy installed here is verified to be at that commit.
4. **Caveman install note:** "packages it lists were not installed (pnpm/yarn lockfile)". This doesn't affect the hooks, which are dependency-free and ran cleanly in the headless session. Only optional sub-tools like `caveman-explore` and `caveman-learn` may be affected.
5. **The Playwright MCP needs a local Chromium** on the CEO's machine (`npx playwright install chromium`). The cloud container has one preinstalled.
