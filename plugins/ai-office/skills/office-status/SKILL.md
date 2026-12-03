---
name: office-status
description: Show the AI Engineering Office task board - what is done, in progress, blocked, and what needs the CEO. Use for "office status", "what's left", "where are we", "/ai-office:office-status".
---

# Office status

1. Read `.ai-office/board.md` and the last 20 lines of `.ai-office/log.md`. If there is no board, say "No office work yet. Start with /ai-office:office <request>." and stop.
2. Reply with:
   - Counts: done / in progress / blocked / not started.
   - **Needs the CEO:** pending approvals, tasks at their attempt limit, open questions.
   - **Blocked:** each blocked task with its blocker.
   - **Next:** the next 1-3 tasks that can start (dependencies done).
3. Do not change the board.
