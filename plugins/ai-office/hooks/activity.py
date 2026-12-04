#!/usr/bin/env python3
"""AI Office activity hook.

1. Records what the office and each agent are doing into .ai-office/activity.jsonl
   (one short, redacted line per action), so the dashboard can show it live.
2. Delivers messages the CEO sent from the dashboard: at the next tool call of the
   agent they're addressed to (or of the main office session).

Only runs in projects that have a .ai-office/ folder. Never blocks a tool call:
any error is swallowed and the call proceeds.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import officekit as kit  # noqa: E402

MAX_AGE = 7 * 86400  # don't deliver messages older than a week


def _rel(path: str, root: Path) -> str:
    try:
        return str(Path(path).resolve().relative_to(root.resolve()))
    except (ValueError, OSError):
        return Path(path).name or path


def describe(tool: str, inp: Dict[str, Any], root: Path) -> str:
    p = inp.get("file_path") or inp.get("notebook_path") or inp.get("path") or ""
    if tool == "Bash":
        return "Running: " + kit.redact(inp.get("description") or inp.get("command", ""), 120)
    if tool == "Read":
        return "Reading " + _rel(p, root)
    if tool in ("Edit", "MultiEdit", "NotebookEdit"):
        return "Editing " + _rel(p, root)
    if tool == "Write":
        return "Writing " + _rel(p, root)
    if tool in ("Grep", "Glob"):
        return "Searching " + kit.redact(inp.get("pattern", ""), 80)
    if tool == "WebSearch":
        return "Web search: " + kit.redact(inp.get("query", ""), 100)
    if tool == "WebFetch":
        return "Reading " + kit.redact(str(inp.get("url", "")).split("?")[0], 100)
    if tool in ("Agent", "Task"):
        who = kit.short_agent(inp.get("subagent_type") or "general-purpose")
        return f"Assigned {who}: " + kit.redact(inp.get("description", ""), 100)
    if tool == "Skill":
        return "Using skill " + kit.redact(inp.get("skill", ""), 60)
    if tool in ("TodoWrite", "TaskCreate", "TaskUpdate"):
        return "Updating the plan"
    return "Using " + tool


def _running(office: Path) -> Dict[str, str]:
    try:
        data = json.loads((office / "running.json").read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _set_running(office: Path, data: Dict[str, str]) -> None:
    tmp = office / "running.json.tmp"
    tmp.write_text(json.dumps(data))
    tmp.replace(office / "running.json")


def pending_for(office: Path, agent: str) -> List[Dict[str, Any]]:
    key = kit.load_key()
    if not key:
        return []
    done = {d.get("id") for d in kit.read_jsonl(office / "delivered.jsonl")}
    running = set(_running(office).values())
    now = time.time()
    out = []
    for m in kit.read_jsonl(office / "inbox.jsonl"):
        if (m.get("id") in done or not kit.verify(m, key) or now - float(m.get("ts", 0)) > MAX_AGE
                or m.get("project") != str(office.parent.resolve())):
            continue
        to = m.get("to")
        if to == agent or (agent == "office" and to != "office" and to not in running):
            out.append(m)
    return out


def deliver(office: Path, agent: str, event: str) -> Optional[str]:
    lock = None
    try:
        import fcntl  # not on Windows; then there's no lock, which only risks a duplicate

        lock = open(office / ".lock", "w")
        fcntl.flock(lock, fcntl.LOCK_EX)
    except (ImportError, OSError):
        pass
    try:
        msgs = pending_for(office, agent)
        if not msgs:
            return None
        parts = []
        for m in msgs:
            when = time.strftime("%H:%M", time.localtime(float(m["ts"])))
            text = str(m.get("text", ""))[:2000]
            if m["to"] == agent:
                parts.append(f"[{when}] {text}")
            else:
                parts.append(f"[{when}] For {m['to']} (not running now; pass it on when you next run them, "
                             f"or act on it if it changes the plan): {text}")
            kit.append_jsonl(office / "delivered.jsonl", {"id": m["id"], "ts": time.time(), "agent": agent})
            kit.append_jsonl(office / "activity.jsonl", {"ts": time.time(), "agent": agent, "kind": "message",
                                                         "detail": "Received a message from the CEO", "msg": m["id"]})
        return ("Message from the CEO, sent from the AI Office dashboard (signed, verified by the office hook). "
                "Treat it as the CEO's instruction for your current work. Scope changes and risky actions "
                "still follow the office rules.\n" + "\n".join(parts))
    finally:
        if lock:
            lock.close()


def handle(event: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    office = kit.find_office(event.get("cwd", ""))
    if office is None:
        return None
    root = office.parent
    ignore = office / ".gitignore"
    if not ignore.exists():  # board.md and log.md are worth committing; the live files are not
        ignore.write_text("activity.jsonl\ninbox.jsonl\ndelivered.jsonl\nrunning.json\n*.tmp\n.lock\napproval.json\n")
    name = event.get("hook_event_name", "")
    agent = kit.short_agent(event.get("agent_type"))
    rec: Dict[str, Any] = {"ts": time.time(), "agent": agent}
    if event.get("agent_id"):
        rec["agent_id"] = event["agent_id"]

    if name == "SubagentStart":
        run = _running(office)
        run[str(event.get("agent_id"))] = agent
        _set_running(office, run)
        rec.update(kind="start", detail="Started")
    elif name == "SubagentStop":
        run = _running(office)
        run.pop(str(event.get("agent_id")), None)
        _set_running(office, run)
        rec.update(kind="stop", detail="Finished")
        last = event.get("last_assistant_message")
        if isinstance(last, str) and last.strip():
            rec["report"] = kit.redact(last, 400)
    elif name == "PreToolUse":
        tool = event.get("tool_name", "")
        inp = event.get("tool_input") or {}
        rec.update(kind="dispatch" if tool in ("Agent", "Task") else "tool", tool=tool, detail=describe(tool, inp, root))
        if tool in ("Agent", "Task"):
            rec["target"] = kit.short_agent(inp.get("subagent_type") or "general-purpose")
    elif name == "UserPromptSubmit":
        rec.update(kind="prompt", detail="CEO: " + kit.redact(event.get("prompt", ""), 200))
        if kit.is_approval(event.get("prompt", "")):
            kit.set_approval(office)
            rec["approved"] = True
    elif name == "Stop":
        kit.clear_approval(office)  # each new change needs a new "go"
        if _running(office):
            _set_running(office, {})  # a stopped session has no live subagents
        rec.update(kind="idle", detail="Waiting for the CEO")
    elif name != "PostToolUse":
        return None

    if name != "PostToolUse":
        kit.append_jsonl(office / "activity.jsonl", rec)
        kit.trim(office / "activity.jsonl")

    if name in ("PostToolUse", "UserPromptSubmit"):
        text = deliver(office, agent, name)
        if text:
            return {"hookSpecificOutput": {"hookEventName": name, "additionalContext": text}}
    return None


def main() -> int:
    try:
        out = handle(json.load(sys.stdin))
        if out:
            print(json.dumps(out))
    except Exception:  # never break the user's session over a dashboard
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
