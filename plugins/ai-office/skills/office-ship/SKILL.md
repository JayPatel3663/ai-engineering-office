---
name: office-ship
description: Prepare a release for CEO approval - verify every task has QA and security evidence, write release notes and a rollback plan, then ask the CEO before any push, tag or deploy. Use for "ship it", "release", "deploy", "/ai-office:office-ship".
disable-model-invocation: true
---

# Office ship (release gate)

1. List the tasks in this release from `.ai-office/board.md`. Every one must be `done` with QA evidence, and high-risk ones with a security PASS. If any is missing, stop and list what's missing.
2. Run the full test suite yourself. Record the command and exit code.
3. Run the `release-manager` agent to write: release notes, the exact ship commands, and a rollback plan.
4. **Ask the CEO for approval**, showing: what ships, the evidence, the commands, the rollback. Wait for an explicit "approve".
5. Only after approval, run the ship commands one at a time. The safety hook will ask again for push and deploy commands; that is expected. Stop at the first failure and report it.
6. Log the release in `.ai-office/log.md`.
