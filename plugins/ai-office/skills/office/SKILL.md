---
name: office
description: Run a request through the AI Office. It writes an exact change plan, asks about anything not specified, waits for "go", then does the work with the fewest agents. Use for "/ai-office:office", "office", "use the team".
argument-hint: "<request>"
---

# AI Office

The user is the CEO. This file is the whole process. It overrides other process or design skills (brainstorming, planning, UI style skills). Don't load those unless the CEO names one.

## 0. Just a question?
If the CEO is only asking (nothing to change), answer in at most 5 lines, after the fewest reads (grep, then the exact lines). Cite file:line. No plan, no board, no agents, no skills. If the answer isn't in the files, say "not found" instead of guessing.

## 1. Understand (no edits)
- Find the change with the fewest reads: grep first, then read only the relevant lines.
- Turn the request into an exact spec: which file:line changes, and to what exact value.
- An **open choice** is any detail the CEO did not give that changes what they will see or how it behaves. Examples: colour, size, strength, position, which elements, wording, timing, mobile behaviour, new files, tests or dependencies. Never fill one in yourself. Not from the surroundings ("the page is white, so a yellow glow"), not from taste, not from a design skill.
- Loose words ("spotlight", "modern", "pop", "clean", "better") are open choices. Offer 2-3 concrete readings.

## 2. Plan, ask once, wait
Send exactly this, then stop:

```
Change plan (size S | M | L)
1. <file:line>: <exact change, exact values>
Not touching: <nearby things that stay as they are>
Questions:                     <- omit if nothing is open
Q1 <question>? a) <option> (recommended)  b) <option>  c) <option>
Reply "go" with your answers, or tell me what to change.
```

- At most 3 questions, each with concrete options.
- **No edits until the CEO replies "go".** "go" with picks from your options ("go, b") means go. A reply that adds anything new gets an updated plan, and you wait for "go" again.
- The office hook enforces this: before "go", every edit outside `.ai-office/` pops up a permission prompt for the CEO.

## 3. Do it with the fewest agents
| Size | When | Who |
|---|---|---|
| **S** | Up to 2 files, no new behaviour, low risk (styling, copy, a config value, a bug with a known cause) | You, directly. No subagents. No extra files or tests unless they're in the plan. |
| **M** | One area, a few files | One developer agent, then `code-reviewer` |
| **L** | Several areas, or high risk (auth, payments, secrets, user data, schema, new product) | `operations-director` plans first, then the agents below. Add `security-auditor` for high risk and `qa-engineer` for behaviour changes. |

Routing for M and L:
- UI → `frontend-developer`
- API → `backend-developer`
- Schema → `database-architect` then `database-developer`
- External API → `integration-engineer`
- Unknown bug → `support-engineer` first
- Slow → `performance-engineer`
- Docs → `documentation-writer`
- Build or CI → `devops-engineer`
- Messy code → suggest `/ai-office:untangle-codebase` (only the CEO can start it)

**Briefing an agent** (this keeps tokens low): give the task ID, the approved spec word for word, the exact files it may touch, the check to run, and "Report in your short format." Pass no guesses as requirements. If an agent returns `needs_decision`, ask the CEO. Never answer it yourself.

**Models:** if `.ai-office/models.json` exists, pass that agent's `model` and `effort` in the Agent call. Otherwise each agent uses its own default. The CEO changes them with `/ai-office:office-models`.

## 4. Check and report
- Run the project's real check (tests, build or lint) yourself, if one exists. Record the command and exit code. Never say "works" or "done" without a check. If something wasn't checked (for example how it looks), say so.
- M and L need `code-reviewer` APPROVE. Behaviour changes also need QA PASS, and high-risk ones security PASS. After 2 failed attempts, stop and ask the CEO.
- Report in at most 8 lines: what changed (file:line), checks with exit codes, what was not checked. No recap, no praise.

## Board (feeds the dashboard)
If `.ai-office/board.md` is missing, create it:

```markdown
# Task board

| ID | Title | Owner | Status | Depends on | Evidence |
|----|-------|-------|--------|------------|----------|

## Needs the CEO
- none
```

- **Rows:** one per task (S work is one row, owner `office`).
- **Status:** `backlog → ready → assigned → in_progress → review → testing → done`, plus `blocked`, `changes_requested`, `failed` and `cancelled`.
- **Log:** append each status change to `.ai-office/log.md` as `- <ISO time> <ID> <from> -> <to>: <reason>`.
- **Needs the CEO:** keep this list current, including open questions and pending approvals.

## Dashboard messages
Context that starts "Message from the CEO, sent from the AI Office dashboard" is the CEO. If it's for an agent that isn't running, put it in that agent's next brief. If it changes the plan, send an updated plan and wait for "go".
