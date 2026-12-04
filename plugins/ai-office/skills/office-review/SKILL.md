---
name: office-review
description: Decide whether a task on the office board may be marked done, using real evidence (tests, independent review, QA and security for risky work). Use for "office review", "is this done", "/ai-office:office-review <task ID>".
argument-hint: "<task ID>"
---

# Office review gate

For task `$ARGUMENTS` on `.ai-office/board.md`:

1. **Run the tests yourself.** Use the project's test command (package.json, pyproject, Makefile or CI config). Record the command and exit code in Evidence. A non-zero exit moves the task to `changes_requested`. Stop there.
2. **Review.** Brief `code-reviewer` with the task's approved spec and its diff. It can't be the agent that wrote the code. `CHANGES` moves the task to `changes_requested`.
3. **QA**, if the task changes behaviour: brief `qa-engineer` with the acceptance checks. Every check needs a recorded PASS.
4. **Security**, if the task touches auth, payments, secrets, user data, uploads or network input: brief `security-auditor`. Critical or High findings move the task to `changes_requested`.
5. If steps 1-4 pass: move the task to `done`, write the evidence on the board and log it.

Report in at most 5 lines: PASS or what blocked it, with the evidence.
