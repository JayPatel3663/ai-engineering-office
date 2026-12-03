---
name: office-dashboard
description: Open a live, read-only web dashboard of the AI Office task board on this computer (http://127.0.0.1:8765). Use for "office dashboard", "show the board in the browser", "/ai-office:office-dashboard".
argument-hint: "[port]"
---

# Office dashboard

Starts a small local web page that shows `.ai-office/board.md` and `.ai-office/log.md` as columns (To do, In progress, Review & test, Blocked, Done), what needs the CEO, and recent activity. It refreshes every 3 seconds.

1. Pick the port: `$ARGUMENTS` if it is a number, otherwise `8765`.
2. Start the server **in the background** (Bash with `run_in_background: true`) from the project root:

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/dashboard/server.py" --dir "$PWD" --port <port>
   ```

3. Check its first output line. If it says the port is in use, retry once with the next port.
4. Tell the CEO:
   - Open **http://127.0.0.1:<port>** in a browser.
   - It runs only on this computer, and it only reads the board. It never changes anything.
   - If there's no board yet, the page says so and fills in once `/ai-office:office` starts.
   - To stop it: ask "stop the dashboard", or close Claude Code.
5. When asked to stop it, stop that background task.

Do not change the server's host. It must stay on 127.0.0.1.

To keep the "Needs you" panel useful, the orchestrator keeps a `## Needs the CEO` list at the bottom of `board.md`. Blocked and failed tasks also show there automatically.
