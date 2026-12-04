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
| `/ai-office:office <request>` | Writes an exact change plan, asks about anything you didn't specify, waits for your "go", then does it with the fewest agents. Plain questions get a short direct answer. |
| `/ai-office:office-status` | What's done, in progress, blocked, and what needs you |
| `/ai-office:office-review <task ID>` | Runs the tests, independent review, QA and (if risky) security audit before a task can be done |
| `/ai-office:office-ship` | Release checklist, notes and rollback plan, then asks you before any push or deploy |
| `/ai-office:office-dashboard [port]` | Opens the live office in your browser at http://127.0.0.1:8765: workflow, every agent and what it's doing, the board, and a message bar to talk to the office or one agent |
| `/ai-office:office-models [preset \| agent model effort]` | Shows or changes each agent's model and effort. Presets: `economy`, `balanced` (default), `quality` |
| `/ai-office:untangle-codebase [area]` | Deep cleanup of the whole codebase: finds copied logic, hidden and needless coupling, dead code and one-off special cases, redesigns them, and keeps going until nothing worth fixing is left. Run it on a new branch with passing tests. |

The board lives in `.ai-office/board.md` and the history in `.ai-office/log.md` in your project.

## How it works (strict by default)

1. **Plan first.** For a change, the office replies with an exact plan: which file:line changes, to what exact value, and what it won't touch.
2. **It asks, it doesn't assume.** Anything you didn't specify that changes the result (colour, size, strength, which elements, wording, new files) becomes a question with 2-3 options. Loose words like "spotlight" or "modern" get concrete options too.
3. **Nothing changes until you say "go".** This is enforced: until your own message says "go" (or "yes", "approve", "go, b"…), any edit to your project files pops up a permission prompt. It locks again when the turn ends, so every new change needs a new "go". To turn this off for a project, put `{"approval": "off"}` in `.ai-office/config.json`.
4. **The fewest agents.** Small jobs (up to 2 files, low risk) are done directly, with no extra agents. Medium jobs get one developer and one reviewer. Only large or risky work gets the full team.
5. **Facts only.** Reports cite file:line and the commands run, and say plainly what wasn't checked.

Measured on the same request ("remove the shadow from the cards and put a spotlight on them") in a test project:

| | Before (0.3) | Now (0.4) |
|---|---|---|
| Asked about colour, style and timing | style only | all three |
| Did anything you didn't ask for | added a border and a test file | no |
| Total cost (plan + do) | $1.09, 103 s, not finished | $0.73, 34 s, finished |

## Models and effort

Each agent has a default model and effort, chosen to match its job:
- **Haiku, low effort:** bookkeeping (project manager, release notes, docs).
- **Sonnet:** building, testing and reviewing.
- **Opus, high effort:** architecture and security.

Change them per project:

```
/ai-office:office-models                         show the table
/ai-office:office-models economy                 cheapest (Haiku + Sonnet low)
/ai-office:office-models quality                 Opus for review, architecture, security
/ai-office:office-models code-reviewer opus high one agent
/ai-office:office-models balanced                back to the defaults
```

Settings are saved in `.ai-office/models.json`, and the office passes them in every agent call. The dashboard shows each agent's model and effort.

## Using fewer tokens

The biggest cost is usually not this plugin. Every message you send carries the descriptions of every plugin and skill you have switched on. In one measured setup, 23 plugins added about **51,000 tokens to every message**, so even "hi" cost $0.20. AI Office adds about 700.

- Turn off plugins you don't use for coding in this project (for example, large marketing or social-media skill packs). Use `/plugin` in Claude Code, or wherever you added them on claude.ai.
- Plugins that inject text at the start of every session, or that make Claude check skills before every reply, add time to every answer.
- Run the main session on Sonnet (`/model sonnet`) for routine work. The office already uses cheaper models for its agents.
- Use `/ai-office:office-models economy` when quality matters less than cost.

## Dashboard

![AI Office dashboard](dashboard/screenshot.png)

`/ai-office:office-dashboard` starts a web page on your computer (dark or light, works on a phone) that shows the office live:

- **Workflow:** how many tasks sit at each gate (Plan → Assign → Build → Review → Test → Done), and a progress ring.
- **Team:** the office and all 20 agents, grouped by area. Each card shows whether the agent is working, what it's doing right now ("Editing app/auth.py", "Running: login tests"), its assignment, its last report and its tasks. Click a card for its full activity.
- **Task board, Needs you, Live activity:** the activity feed fills in as agents work.
- **Message bar:** send a message to the office or to one agent. It reaches that agent at its next step. If the agent isn't running, the office gets it and passes it on. Each message shows when it's delivered and to whom.

How it gets the activity: a second hook (`hooks/activity.py`) writes one short line per action to `.ai-office/activity.jsonl`. It only runs in projects that have a `.ai-office/` folder. It hides things that look like secrets (tokens, passwords, keys) and never blocks a tool call. The live files are git-ignored automatically.

Security:
- The page listens on `127.0.0.1` only and refuses other host names, so other devices and other websites can't read it or send messages.
- Sending a message needs the page's own origin and a per-run token. Messages are signed with a key stored outside the project (`~/.claude/ai-office/inbox.key`), so a cloned repo can't plant a fake "message from the CEO".
- The only file it writes is `.ai-office/inbox.jsonl`.

Pick another port with `/ai-office:office-dashboard 9000`. To stop it, say "stop the dashboard" or close Claude Code. To run it yourself: `python3 <plugin folder>/dashboard/server.py --dir <your project> --open`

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

Reviewers, QA and auditors can't edit files, and nobody reviews their own work. Every agent follows the same strict rules: do only what the brief says, return `needs_decision` instead of choosing for you, read only what the change needs, and cite evidence. The agent files are generated from one table: `tools/build_agents.py`.

## Untangle (third-party)

`untangle-codebase` comes from [caldoai/skills](https://github.com/caldoai/skills) (MIT). It is bundled unchanged; see `skills/untangle-codebase/SOURCE.md` for the commit and hash. Only you can start it.

It's a large refactor that keeps going until done, so:
- Start it on a new git branch.
- Make sure your tests pass first.
- Review the result before merging.

It asks you whether to also remove useless comments and tests.

## Safety hook

(This is `hooks/gate.py`. The dashboard's activity hook is separate and never blocks anything.)

Before every shell command, and before reading or editing a file, the hook checks:

- **Always blocked:** deleting `/` or your home folder, piping a download into a shell (`curl … | sh`), overwriting a disk.
- **Asks you first (approval lock):** editing project files before you've said "go" (see How it works).
- **Asks you first:** `git push`, `git reset --hard`, history rewrites, recursive deletes, `DROP`/`TRUNCATE`, package publishing, deploys (Wrangler, Vercel, Netlify, Fly, Firebase), Kubernetes/Terraform/Helm, cloud CLIs (`aws`, `gcloud`, `az`), `sudo`, and reading or editing `.env`, keys and credential files.

If the hook can't read a tool call, it asks rather than letting it through.

**Limits.** The hook matches command text, so a determined workaround (for example, a script that pushes, or a shell command that writes a file) can get past it. It's a guard rail, not a sandbox. The gates in the skills are instructions Claude follows: they make skipping a step visible, but no server enforces them.

## Works better with (optional)

The office doesn't load other skills on its own: big process and design skills cost tokens and push their own choices. Name one in your request if you want it used (for example, "use the Playwright MCP to check the page").

## Run the tests

```bash
python3 -m unittest discover -s plugins/ai-office/tests
```
