#!/usr/bin/env python3
"""AI Office dashboard: a live view of the office on this computer.

Run:  python3 server.py [--dir PROJECT] [--port 8765] [--open]
Then open http://127.0.0.1:8765

Shows the workflow, every agent and what it is doing, the task board, the activity
feed, and lets the CEO message the office or one agent.

- Listens on 127.0.0.1 only and rejects other Host names (blocks DNS rebinding).
- Reads .ai-office/ files. The only thing it writes is a signed message to
  .ai-office/inbox.jsonl, and only for a same-origin request carrying this run's token.
- Standard library only (Python 3.8+).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import sys
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

PLUGIN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN / "hooks"))
import officekit as kit  # noqa: E402

HOST = "127.0.0.1"
MAX_BYTES = 2_000_000
LOG_LINES = 40
FEED = 150
STALE = 30 * 60  # a "running" agent with no activity for this long is shown as idle
MSG_MAX = 2000

COLUMNS = [
    ("todo", "To do", {"backlog", "ready", "assigned"}),
    ("doing", "In progress", {"in_progress"}),
    ("review", "Review & test", {"review", "testing", "changes_requested"}),
    ("blocked", "Blocked", {"blocked", "failed"}),
    ("done", "Done", {"done", "cancelled"}),
]

STAGES = [
    ("plan", "Plan", {"backlog", "ready"}),
    ("assign", "Assign", {"assigned"}),
    ("build", "Build", {"in_progress"}),
    ("review", "Review", {"review", "changes_requested"}),
    ("test", "Test", {"testing"}),
    ("done", "Done", {"done"}),
]

AREAS = [
    ("management", "Management", ["operations-director", "project-manager"]),
    ("product", "Product", ["product-manager", "business-analyst"]),
    ("architecture", "Architecture", ["solution-architect", "database-architect", "technical-researcher"]),
    ("development", "Development", ["frontend-developer", "backend-developer", "database-developer", "integration-engineer"]),
    ("quality", "Quality", ["code-simplifier", "code-reviewer", "qa-engineer", "security-auditor", "performance-engineer"]),
    ("operations", "Operations", ["devops-engineer", "release-manager", "support-engineer"]),
    ("docs", "Docs", ["documentation-writer"]),
]

SEPARATOR = re.compile(r"^:?-{2,}:?$")
NEEDS_CEO = re.compile(r"^#+\s*needs\s+(the\s+)?ceo\b", re.IGNORECASE)


# ---------- board ----------

def _read(path: Path) -> Optional[str]:
    try:
        with path.open("r", encoding="utf-8", errors="replace") as f:
            return f.read(MAX_BYTES)
    except (FileNotFoundError, IsADirectoryError, NotADirectoryError, PermissionError):
        return None


def _cells(line: str) -> List[str]:
    inner = line.strip()
    inner = inner[1:] if inner.startswith("|") else inner
    inner = inner[:-1] if inner.endswith("|") else inner
    return [p.strip().replace("\\|", "|") for p in re.split(r"(?<!\\)\|", inner)]


def _clean(value: str) -> str:
    return value.replace("`", "").strip()


def norm_status(value: str) -> str:
    return re.sub(r"[\s-]+", "_", _clean(value).lower())


def column_of(status: str) -> str:
    for key, _, statuses in COLUMNS:
        if status in statuses:
            return key
    return "todo"


def parse_board(text: str) -> Dict[str, Any]:
    """Tasks from the first table with ID and Status columns, plus the Needs-the-CEO list."""
    lines = text.splitlines()
    tasks: List[Dict[str, str]] = []
    header: Optional[List[str]] = None
    for line in lines:
        if not line.strip().startswith("|"):
            if header is not None:
                break
            continue
        cells = _cells(line)
        if header is None:
            names = [c.lower() for c in cells]
            if "id" in names and "status" in names:
                header = names
            continue
        if all(SEPARATOR.match(c) for c in cells if c):
            continue
        row = {header[i]: _clean(cells[i]) if i < len(cells) else "" for i in range(len(header))}
        if not row.get("id"):
            continue
        status = norm_status(row.get("status", ""))
        tasks.append({
            "id": row.get("id", ""),
            "title": row.get("title", ""),
            "owner": kit.short_agent(row.get("owner", "")) if row.get("owner") else "",
            "status": status,
            "depends": row.get("depends on", row.get("depends", "")),
            "evidence": row.get("evidence", ""),
            "column": column_of(status),
        })

    needs: List[str] = []
    in_section = False
    for line in lines:
        if line.lstrip().startswith("#"):
            in_section = bool(NEEDS_CEO.match(line.strip()))
            continue
        item = re.match(r"^\s*[-*]\s+(.*\S)", line)
        if in_section and item and item.group(1).lower() not in {"none", "nothing", "(none)"}:
            needs.append(item.group(1))
    return {"tasks": tasks, "needs_ceo": needs}


def parse_log(text: str) -> List[str]:
    entries = [m.group(1) for m in (re.match(r"^\s*[-*]\s+(.*\S)", l) for l in text.splitlines()) if m]
    return list(reversed(entries[-LOG_LINES:]))


# ---------- team ----------

def roster() -> List[Dict[str, str]]:
    area_of = {name: key for key, _, names in AREAS for name in names}
    out = []
    for f in sorted((PLUGIN / "agents").glob("*.md")):
        text = _read(f) or ""
        fm = re.match(r"^---\s*\n(.*?)\n---", text, re.S)
        meta = dict(re.findall(r"^(\w+):\s*(.*)$", fm.group(1), re.M)) if fm else {}
        name = meta.get("name", f.stem).strip()
        desc = meta.get("description", "").strip().strip('"')
        desc = re.split(r"(?<=\.)\s", desc, maxsplit=1)[0]
        out.append({"name": name, "area": area_of.get(name, "development"), "description": desc[:200],
                    "model": meta.get("model", "inherit").strip(), "effort": meta.get("effort", "").strip()})
    order = [n for _, _, names in AREAS for n in names]
    out.sort(key=lambda a: order.index(a["name"]) if a["name"] in order else 99)
    return out


def team_state(office: Path, members: List[Dict[str, str]], tasks: List[Dict[str, str]], now: float) -> Dict[str, Any]:
    events = kit.read_jsonl(office / "activity.jsonl", 800_000)
    try:
        running_raw = json.loads((office / "running.json").read_text())
        running: Set[str] = set(running_raw.values()) if isinstance(running_raw, dict) else set()
    except (OSError, ValueError):
        running = set()

    last: Dict[str, Dict[str, Any]] = {}
    actions: Dict[str, int] = {}
    assignment: Dict[str, Dict[str, Any]] = {}
    report: Dict[str, Dict[str, Any]] = {}
    for e in events:
        a = str(e.get("agent", "office"))
        last[a] = e
        if e.get("kind") == "tool":
            actions[a] = actions.get(a, 0) + 1
        if e.get("kind") == "dispatch" and e.get("target"):
            assignment[str(e["target"])] = {"ts": e.get("ts"), "detail": re.sub(r"^Assigned [^:]+:\s*", "", str(e.get("detail", "")))}
        if e.get("kind") == "stop" and e.get("report"):
            report[a] = {"ts": e.get("ts"), "text": e["report"]}

    try:
        overrides = json.loads((office / "models.json").read_text())
        overrides = overrides if isinstance(overrides, dict) else {}
    except (OSError, ValueError):
        overrides = {}

    def card(name: str, area: str, description: str, model: str = "", effort: str = "") -> Dict[str, Any]:
        o = overrides.get(name) if isinstance(overrides.get(name), dict) else {}
        le = last.get(name)
        fresh = bool(le) and now - float(le.get("ts", 0)) < STALE
        if name == "office":
            status = "working" if fresh and le and le.get("kind") != "idle" else ("idle" if le else "off")
        elif name in running and fresh:
            status = "working"
        elif le:
            status = "done"
        else:
            status = "off"
        return {
            "name": name, "area": area, "description": description, "status": status,
            "model": str(o.get("model") or model), "effort": str(o.get("effort") or effort),
            "last": {"ts": le.get("ts"), "detail": le.get("detail", "")} if le else None,
            "actions": actions.get(name, 0),
            "assignment": assignment.get(name),
            "report": report.get(name),
            "tasks": [{"id": t["id"], "title": t["title"], "status": t["status"]} for t in tasks if t.get("owner") == name],
        }

    agents = [card("office", "office", "The orchestrator: plans, routes work to agents, enforces the gates.")]
    agents += [card(m["name"], m["area"], m["description"], m.get("model", ""), m.get("effort", "")) for m in members]
    feed = [{"ts": e.get("ts"), "agent": e.get("agent", "office"), "kind": e.get("kind"), "detail": e.get("detail", ""),
             "report": e.get("report")} for e in events[-FEED:]]
    return {"agents": agents, "feed": list(reversed(feed)), "areas": [{"key": k, "label": l} for k, l, _ in AREAS]}


def messages(office: Path) -> List[Dict[str, Any]]:
    key = kit.load_key()
    delivered = {d.get("id"): d for d in kit.read_jsonl(office / "delivered.jsonl")}
    out = []
    for m in kit.read_jsonl(office / "inbox.jsonl")[-60:]:
        d = delivered.get(m.get("id"))
        status = "delivered" if d else ("queued" if kit.verify(m, key) else "unverified")
        out.append({"id": m.get("id"), "ts": m.get("ts"), "to": m.get("to"), "text": str(m.get("text", ""))[:MSG_MAX],
                    "status": status, "delivered_to": d.get("agent") if d else None,
                    "delivered_ts": d.get("ts") if d else None})
    return out


def snapshot(project: Path, members: Optional[List[Dict[str, str]]] = None, token: str = "") -> Dict[str, Any]:
    office = project / ".ai-office"
    board_path, log_path = office / "board.md", office / "log.md"
    board_text, log_text = _read(board_path), _read(log_path)
    now = time.time()
    board = parse_board(board_text) if board_text is not None else {"tasks": [], "needs_ceo": []}
    tasks = board["tasks"]
    members = members if members is not None else roster()
    team = team_state(office, members, tasks, now)

    counted = [t for t in tasks if t["status"] != "cancelled"]
    done = sum(1 for t in counted if t["status"] == "done")
    stages = [{"key": k, "label": l, "count": sum(1 for t in tasks if t["status"] in s)} for k, l, s in STAGES]
    mtimes = [p.stat().st_mtime for p in (board_path, log_path, office / "activity.jsonl") if p.exists()]
    return {
        "project": project.name or str(project),
        "exists": board_text is not None,
        "tasks": tasks,
        "needs_ceo": board["needs_ceo"],
        "log": parse_log(log_text) if log_text else [],
        "columns": [{"key": k, "label": label} for k, label, _ in COLUMNS],
        "stages": stages,
        "blocked": sum(1 for t in tasks if t["status"] in ("blocked", "failed")),
        "progress": {"done": done, "total": len(counted)},
        "messages": messages(office),
        "updated": max(mtimes) if mtimes else None,
        "now": now,
        "token": token,
        **team,
    }


def write_message(project: Path, to: str, text: str) -> Dict[str, Any]:
    office = project / ".ai-office"
    office.mkdir(exist_ok=True)
    key = kit.load_key(create=True)
    assert key
    msg = {"id": secrets.token_hex(8), "ts": time.time(), "to": to, "text": text, "project": str(project)}
    msg["sig"] = kit.sign(msg, key)
    kit.append_jsonl(office / "inbox.jsonl", msg)
    kit.append_jsonl(office / "activity.jsonl", {"ts": msg["ts"], "agent": "ceo", "kind": "sent",
                                                 "detail": f"CEO → {to}: " + kit.redact(text, 200)})
    return msg


# ---------- http ----------

ASSETS = Path(__file__).resolve().parent / "static"
FILES = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"), "/app.css": ("app.css", "text/css")}
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; "
       "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


def make_handler(project: Path, port_ref: List[int], token: str) -> type:
    members = roster()
    names = {m["name"] for m in members} | {"office"}

    class Handler(BaseHTTPRequestHandler):
        server_version = "ai-office-dashboard"
        sys_version = ""

        def log_message(self, format: str, *args: Any) -> None:
            pass

        def _send(self, code: int, body: bytes, ctype: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", f"{ctype}; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", CSP)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def _json(self, code: int, obj: Any) -> None:
            self._send(code, json.dumps(obj).encode("utf-8"), "application/json")

        def _origins(self) -> Set[str]:
            return {f"127.0.0.1:{port_ref[0]}", f"localhost:{port_ref[0]}"}

        def _host_ok(self) -> bool:
            return (self.headers.get("Host") or "").lower() in self._origins()

        def do_GET(self) -> None:
            if not self._host_ok():
                self._send(403, b"Forbidden host", "text/plain")
                return
            path = self.path.split("?", 1)[0]
            if path in ("/api/state", "/api/board"):
                self._json(200, snapshot(project, members, token))
            elif path in FILES:
                name, ctype = FILES[path]
                self._send(200, (ASSETS / name).read_bytes(), ctype)
            else:
                self._send(404, b"Not found", "text/plain")

        do_HEAD = do_GET

        def do_POST(self) -> None:
            if not self._host_ok():
                self._send(403, b"Forbidden host", "text/plain")
                return
            if self.path != "/api/message":
                self._send(405, b"Method not allowed", "text/plain")
                return
            origin = (self.headers.get("Origin") or "").lower()
            if origin not in {"http://" + o for o in self._origins()}:
                self._json(403, {"error": "Cross-origin request refused."})
                return
            if not secrets.compare_digest(self.headers.get("X-Office-Token") or "", token):
                self._json(403, {"error": "Missing or wrong token. Reload the page."})
                return
            if (self.headers.get("Content-Type") or "").split(";")[0].strip() != "application/json":
                self._json(415, {"error": "Send JSON."})
                return
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = -1
            if not 0 < length <= 16_000:
                self._json(413, {"error": "Message too large."})
                return
            try:
                body = json.loads(self.rfile.read(length))
                to, text = str(body.get("to", "")), str(body.get("text", "")).strip()
            except (ValueError, AttributeError):
                self._json(400, {"error": "Bad JSON."})
                return
            if to not in names:
                self._json(422, {"error": "Unknown agent."})
                return
            if not text or len(text) > MSG_MAX:
                self._json(422, {"error": f"Write 1 to {MSG_MAX} characters."})
                return
            msg = write_message(project, to, text)
            self._json(201, {"id": msg["id"], "status": "queued"})

        def _deny(self) -> None:
            self._send(405, b"Method not allowed", "text/plain")

        do_PUT = do_PATCH = do_DELETE = _deny

    return Handler


def make_server(project: Path, port: int) -> ThreadingHTTPServer:
    port_ref = [port]
    server = ThreadingHTTPServer((HOST, port), make_handler(project, port_ref, secrets.token_urlsafe(24)))
    port_ref[0] = server.server_address[1]
    server.daemon_threads = True
    return server


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="AI Office dashboard (127.0.0.1 only)")
    ap.add_argument("--dir", default=os.getcwd(), help="project folder that holds .ai-office/ (default: current folder)")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--open", action="store_true", help="open the dashboard in your browser")
    args = ap.parse_args(argv)

    project = Path(args.dir).expanduser().resolve()
    try:
        server = make_server(project, args.port)
    except OSError as e:
        print(f"Could not start on port {args.port} ({e.strerror}). Try --port {args.port + 1}.", file=sys.stderr)
        return 1
    url = f"http://{HOST}:{server.server_address[1]}"
    print(f"AI Office dashboard for {project}\n  {url}\n(Ctrl+C to stop)", flush=True)
    if not (project / ".ai-office" / "board.md").exists():
        print("No .ai-office/board.md yet. The page will fill in once /ai-office:office starts.", flush=True)
    if args.open:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
