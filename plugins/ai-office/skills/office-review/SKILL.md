---
name: office-review
description: Decide whether a task on the office board may be marked done, using real evidence - run the tests, get an independent code review, QA and (for risky work) a security audit. Use for "office review", "is this done", "close task", "/ai-office:office-review <task ID>".
---

# Office review gate

Argument: a task ID from `.ai-office/board.md` (or "all in testing").

For the task:
1. **Tests, run by you.** Find the project's test command (package.json, pyproject, Makefile, CI config). Run it. Record command and exit code in the Evidence column. Non-zero means FAIL: move the task to `changes_requested` and stop.
2. **Independent review.** Run the `code-reviewer` agent on the task's diff. It must not be the agent that wrote it. `REQUEST_CHANGES` → `changes_requested` with the findings.
3. **QA.** Run the `qa-engineer` agent with the task's acceptance criteria. Every criterion needs a recorded PASS.
4. **Security.** If the task touches auth, payments, secrets, user data, file uploads or external input from the network, run the `security-auditor` agent. Critical or High findings → `changes_requested`.
5. Only when 1-4 all pass, move the task to `done`, write the evidence (commands + exit codes + decisions) on the board, and log it.

Report to the CEO in a few lines: PASS or what blocked it, with the evidence.
