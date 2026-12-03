"""Dashboard tests. Run: python3 -m unittest discover -s plugins/ai-office/tests"""

import http.client
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dashboard"))
import server  # noqa: E402

BOARD = """# Task board

| ID | Title | Owner | Status | Depends on | Evidence |
|----|-------|-------|--------|------------|----------|
| T1 | Login form | frontend-developer | `done` | - | npm test exit 0 |
| T2 | Session API \\| cookies | backend-developer | in_progress | T1 | |
| T3 | Rate limit | backend-developer | blocked | T2 | |
| T4 | Review | code-reviewer | changes_requested | T2 | |
| T5 | Odd | qa-engineer | something-new | | |

Notes after the table | not a task |

## Needs the CEO
- Approve git push for T1
- none
"""

LOG = "- 2026-12-03T10:00Z T1 ready -> assigned: start\n- 2026-12-03T10:05Z T1 review -> done: QA PASS\n"


class Parse(unittest.TestCase):
    def test_board(self) -> None:
        b = server.parse_board(BOARD)
        self.assertEqual([t["id"] for t in b["tasks"]], ["T1", "T2", "T3", "T4", "T5"])
        cols = {t["id"]: t["column"] for t in b["tasks"]}
        self.assertEqual(cols, {"T1": "done", "T2": "doing", "T3": "blocked", "T4": "review", "T5": "todo"})
        self.assertEqual(b["tasks"][0]["status"], "done")  # backticks stripped
        self.assertEqual(b["tasks"][1]["title"], "Session API | cookies")  # escaped pipe
        self.assertEqual(b["tasks"][4]["status"], "something_new")
        self.assertEqual(b["needs_ceo"], ["Approve git push for T1"])

    def test_log_newest_first(self) -> None:
        self.assertTrue(server.parse_log(LOG)[0].endswith("QA PASS"))

    def test_no_board(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            s = server.snapshot(Path(d))
            self.assertFalse(s["exists"])
            self.assertEqual(s["tasks"], [])


class Live(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        office = Path(self.tmp.name) / ".ai-office"
        office.mkdir()
        (office / "board.md").write_text(BOARD, encoding="utf-8")
        (office / "log.md").write_text(LOG, encoding="utf-8")
        (Path(self.tmp.name) / "secret.txt").write_text("nope", encoding="utf-8")
        self.srv = server.make_server(Path(self.tmp.name), 0)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self) -> None:
        self.srv.shutdown()
        self.srv.server_close()
        self.tmp.cleanup()

    def req(self, method: str, path: str, host: str = "") -> http.client.HTTPResponse:
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        c.request(method, path, headers={"Host": host or f"127.0.0.1:{self.port}"})
        r = c.getresponse()
        r.body = r.read()  # type: ignore[attr-defined]
        c.close()
        return r

    def test_binds_loopback_only(self) -> None:
        self.assertEqual(self.srv.server_address[0], "127.0.0.1")

    def test_page_and_api(self) -> None:
        r = self.req("GET", "/")
        self.assertEqual(r.status, 200)
        self.assertIn("script-src 'self'", r.getheader("Content-Security-Policy") or "")
        self.assertEqual(r.getheader("Cache-Control"), "no-store")
        for asset in ["/app.js", "/app.css"]:
            self.assertEqual(self.req("GET", asset).status, 200, asset)
        data = json.loads(self.req("GET", "/api/board").body)  # type: ignore[attr-defined]
        self.assertTrue(data["exists"])
        self.assertEqual(len(data["tasks"]), 5)
        self.assertEqual(len(data["log"]), 2)
        self.assertEqual(self.req("GET", "/api/board", host=f"localhost:{self.port}").status, 200)

    def test_rejects_foreign_host(self) -> None:
        self.assertEqual(self.req("GET", "/api/board", host="evil.example:80").status, 403)

    def test_read_only_and_no_other_files(self) -> None:
        for method in ["POST", "PUT", "DELETE", "PATCH"]:
            self.assertEqual(self.req(method, "/api/board").status, 405, method)
        for path in ["/secret.txt", "/../secret.txt", "/.ai-office/board.md", "/server.py", "/static/app.js"]:
            self.assertEqual(self.req("GET", path).status, 404, path)

    def test_port_in_use(self) -> None:
        self.assertEqual(server.main(["--dir", self.tmp.name, "--port", str(self.port)]), 1)


if __name__ == "__main__":
    unittest.main()
