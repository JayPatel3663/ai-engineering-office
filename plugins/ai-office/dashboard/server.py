#!/usr/bin/env python3
"""AI Office dashboard: a read-only live view of .ai-office/board.md and log.md.

Run:  python3 server.py [--dir PROJECT] [--port 8765] [--open]
Then open http://127.0.0.1:8765

- Listens on 127.0.0.1 only, so nothing outside this computer can reach it.
- Only reads the two board files. It never writes anything.
- Standard library only (Python 3.8+).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional

HOST = "127.0.0.1"
MAX_BYTES = 2_000_000  # ignore anything past this; a board should never be this big
LOG_LINES = 40

COLUMNS = [
    ("todo", "To do", {"backlog", "ready", "assigned"}),
    ("doing", "In progress", {"in_progress"}),
    ("review", "Review & test", {"review", "testing", "changes_requested"}),
    ("blocked", "Blocked", {"blocked", "failed"}),
    ("done", "Done", {"done", "cancelled"}),
]

SEPARATOR = re.compile(r"^:?-{2,}:?$")
NEEDS_CEO = re.compile(r"^#+\s*needs\s+(the\s+)?ceo\b", re.IGNORECASE)


def _read(path: Path) -> Optional[str]:
    try:
        with path.open("r", encoding="utf-8", errors="replace") as f:
            return f.read(MAX_BYTES)
    except (FileNotFoundError, IsADirectoryError, PermissionError):
        return None


def _cells(line: str) -> List[str]:
    inner = line.strip()
    inner = inner[1:] if inner.startswith("|") else inner
    inner = inner[:-1] if inner.endswith("|") else inner
    parts = re.split(r"(?<!\\)\|", inner)
    return [p.strip().replace("\\|", "|") for p in parts]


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
    """Return the tasks from the first table with ID and Status columns, plus the Needs-the-CEO list."""
    lines = text.splitlines()
    tasks: List[Dict[str, str]] = []
    header: Optional[List[str]] = None
    for line in lines:
        if not line.strip().startswith("|"):
            if header is not None:
                break  # end of the task table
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
            "owner": row.get("owner", ""),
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


def snapshot(project: Path) -> Dict[str, Any]:
    office = project / ".ai-office"
    board_path, log_path = office / "board.md", office / "log.md"
    board_text, log_text = _read(board_path), _read(log_path)
    data: Dict[str, Any] = {
        "project": project.name or str(project),
        "exists": board_text is not None,
        "tasks": [],
        "needs_ceo": [],
        "log": parse_log(log_text) if log_text else [],
        "columns": [{"key": k, "label": label} for k, label, _ in COLUMNS],
        "updated": None,
        "now": time.time(),
    }
    if board_text is not None:
        data.update(parse_board(board_text))
        mtimes = [p.stat().st_mtime for p in (board_path, log_path) if p.exists()]
        data["updated"] = max(mtimes) if mtimes else None
    return data


ASSETS = Path(__file__).resolve().parent / "static"
FILES = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"), "/app.css": ("app.css", "text/css")}
CSP = "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"


def make_handler(project: Path, port_ref: List[int]) -> type:
    class Handler(BaseHTTPRequestHandler):
        server_version = "ai-office-dashboard"
        sys_version = ""

        def log_message(self, format: str, *args: Any) -> None:  # quiet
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

        def _host_ok(self) -> bool:
            # Blocks DNS-rebinding: a web page on another site can't read this through a fake hostname.
            host = (self.headers.get("Host") or "").lower()
            return host in {f"127.0.0.1:{port_ref[0]}", f"localhost:{port_ref[0]}"}

        def do_GET(self) -> None:
            if not self._host_ok():
                self._send(403, b"Forbidden host", "text/plain")
                return
            path = self.path.split("?", 1)[0]
            if path == "/api/board":
                body = json.dumps(snapshot(project)).encode("utf-8")
                self._send(200, body, "application/json")
            elif path in FILES:
                name, ctype = FILES[path]
                self._send(200, (ASSETS / name).read_bytes(), ctype)
            else:
                self._send(404, b"Not found", "text/plain")

        do_HEAD = do_GET

        def _deny(self) -> None:
            self._send(405, b"Read-only", "text/plain")

        do_POST = do_PUT = do_PATCH = do_DELETE = _deny

    return Handler


def make_server(project: Path, port: int) -> ThreadingHTTPServer:
    port_ref = [port]
    server = ThreadingHTTPServer((HOST, port), make_handler(project, port_ref))
    port_ref[0] = server.server_address[1]  # real port when 0 was asked for
    server.daemon_threads = True
    return server


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="AI Office dashboard (read-only, 127.0.0.1 only)")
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
