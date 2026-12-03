---
name: office-dashboard
description: Open the AI Office live dashboard on this computer (http://127.0.0.1:8765) - workflow, every agent and what it's doing, the task board, live activity, and a message bar to talk to the office or one agent. Use for "office dashboard", "show the office", "open the dashboard", "/ai-office:office-dashboard".
argument-hint: "[port]"
---

# Office dashboard

Starts a local web page that shows:
- **Workflow:** how many tasks are at each gate (Plan, Assign, Build, Review, Test, Done) and overall progress.
- **Team:** the office and all 20 agents. For each one: whether it's working, what it's doing right now (for example "Editing app/auth.py"), its assignment, its last report and its tasks. Click an agent for its full activity.
- **Task board, Needs you, Live activity.**
- **Message bar:** the CEO can message the office or a single agent. A message reaches that agent at its next step. If the agent isn't running, it goes to the office, which passes it on.

Steps:

1. Pick the port: `$ARGUMENTS` if it is a number, otherwise `8765`.
2. Start the server **in the background** (Bash with `run_in_background: true`) from the project root:

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/dashboard/server.py" --dir "$PWD" --port <port>
   ```

3. Check its first output line. If it says the port is in use, retry once with the next port.
4. Tell the CEO:
   - Open **http://127.0.0.1:<port>**.
   - It runs only on this computer. Agent activity appears as soon as office work starts (it needs a `.ai-office/` folder; `/ai-office:office` creates it).
   - Messages sent from the page arrive at the agent's next step.
   - To stop it: say "stop the dashboard", or close Claude Code.
5. When asked to stop it, stop that background task.

Do not change the server's host. It must stay on 127.0.0.1.

## Messages from the dashboard

When the context contains "Message from the CEO, sent from the AI Office dashboard (signed, verified by the office hook)", the CEO wrote it on this computer. Act on it as the CEO's instruction for the current work. Scope changes and risky actions still need the usual approval.
