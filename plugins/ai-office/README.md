# AI Office (Claude Code plugin)

A software team inside Claude Code. You are the CEO: you give the request and approve the risky steps. Twenty specialist agents plan, build, review, test and secure the work, and a task board in your project tracks it.

## Install

In Claude Code:

```
/plugin marketplace add JayPatel3663/ai-engineering-office
/plugin install ai-office@ai-office
```

Or from a terminal:

```bash
claude plugin marketplace add JayPatel3663/ai-engineering-office
claude plugin install ai-office@ai-office
```

It runs on your Claude subscription, on your computer. There's no server and no API key. Needs `python3` (for the safety hook).

## Use

| Command | What it does |
|---|---|
| `/ai-office:office <request>` | Plans the work, shows you the plan, waits for "go", then routes tasks to the agents and enforces the gates |
| `/ai-office:office-status` | What's done, in progress, blocked, and what needs you |
| `/ai-office:office-review <task ID>` | Runs the tests, independent review, QA and (if risky) security audit before a task can be done |
| `/ai-office:office-ship` | Release checklist, notes and rollback plan, then asks you before any push or deploy |
| `/ai-office:office-dashboard [port]` | Opens a live board in your browser at http://127.0.0.1:8765. Only reachable from your computer, read-only, refreshes every 3 seconds |
| `/ai-office:untangle-codebase [area]` | Deep cleanup of the whole codebase: finds copied logic, hidden and needless coupling, dead code and one-off special cases, redesigns them, and keeps going until nothing worth fixing is left. Run it on a new branch with passing tests. |

The board lives in `.ai-office/board.md` and the history in `.ai-office/log.md` in your project.

## Dashboard

`/ai-office:office-dashboard` starts a small web page on your computer that shows the board as columns (To do, In progress, Review & test, Blocked, Done), a "Needs you" panel, and recent activity. It updates by itself while the agents work.

- It listens on `127.0.0.1` only and refuses requests for any other host name, so other devices and other websites can't read it.
- It only reads the two board files. It can't change anything.
- Pick another port with `/ai-office:office-dashboard 9000`. To stop it, say "stop the dashboard" or close Claude Code.
- To run it yourself without Claude: `python3 <plugin folder>/dashboard/server.py --dir <your project> --open`

## The team

| Area | Agents |
|---|---|
| Management | operations-director, project-manager |
| Product | product-manager, business-analyst |
| Architecture | solution-architect, database-architect, technical-researcher |
| Development | frontend-developer, backend-developer, database-developer, integration-engineer |
| Quality | code-simplifier, code-reviewer, qa-engineer, security-auditor, performance-engineer |
| Operations | devops-engineer, release-manager, support-engineer |
| Docs | documentation-writer |

Reviewers, QA and auditors cannot edit files. Nobody reviews their own work.

## Untangle (third-party)

`untangle-codebase` comes from [caldoai/skills](https://github.com/caldoai/skills) (MIT). It is bundled unchanged; see `skills/untangle-codebase/SOURCE.md` for the commit and hash. Only you can start it.

It's a large refactor that keeps going until done, so:
- Start it on a new git branch.
- Make sure your tests pass first.
- Review the result before merging.

It asks you whether to also remove useless comments and tests.

## Safety hook

Before every shell command, and before reading or editing a file, the hook checks:

- **Always blocked:** deleting `/` or your home folder, piping a download into a shell (`curl … | sh`), overwriting a disk.
- **Asks you first:** `git push`, `git reset --hard`, history rewrites, recursive deletes, `DROP`/`TRUNCATE`, package publishing, deploys (Wrangler, Vercel, Netlify, Fly, Firebase), Kubernetes/Terraform/Helm, cloud CLIs (`aws`, `gcloud`, `az`), `sudo`, and reading or editing `.env`, keys and credential files.

If the hook can't read a tool call, it asks rather than letting it through.

**Limits.** The hook matches command text, so a determined workaround (for example, a script that pushes) can get past it. It's a guard rail, not a sandbox. The gates in the skills are instructions Claude follows: they make skipping a step visible, but no server enforces them.

## Works better with (optional)

The agents use these skills when you have them installed: Superpowers, Ponytail, Code Review and Quality, Code Simplification, Cloudflare Security Audit, UI UX Pro Max, Impeccable, the Playwright MCP and gstack. Everything works without them.

## Run the tests

```bash
python3 -m unittest discover -s plugins/ai-office/tests
```
