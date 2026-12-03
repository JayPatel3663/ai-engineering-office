"""Activity hook and dashboard messaging tests. Run: python3 -m unittest discover -s plugins/ai-office/tests"""

import http.client
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOOK = ROOT / "hooks" / "activity.py"
sys.path.insert(0, str(ROOT / "hooks"))
sys.path.insert(0, str(ROOT / "dashboard"))
import officekit as kit  # noqa: E402
import server  # noqa: E402


class Base(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.project = Path(self.tmp.name, "proj").resolve()
        (self.project / ".ai-office").mkdir(parents=True)
        self.office = self.project / ".ai-office"
        self.env = dict(os.environ, AI_OFFICE_KEY_FILE=str(Path(self.tmp.name, "key")))
        self._old = os.environ.get("AI_OFFICE_KEY_FILE")
        os.environ["AI_OFFICE_KEY_FILE"] = self.env["AI_OFFICE_KEY_FILE"]

    def tearDown(self) -> None:
        if self._old is None:
            os.environ.pop("AI_OFFICE_KEY_FILE", None)
        else:
            os.environ["AI_OFFICE_KEY_FILE"] = self._old
        self.tmp.cleanup()

    def hook(self, event: dict, cwd: str = "") -> dict:
        event = {"cwd": cwd or str(self.project), **event}
        out = subprocess.run([sys.executable, str(HOOK)], input=json.dumps(event), capture_output=True,
                             text=True, env=self.env, check=True)
        return json.loads(out.stdout) if out.stdout.strip() else {}

    def activity(self) -> list:
        return kit.read_jsonl(self.office / "activity.jsonl")


class Hook(Base):
    def test_records_agent_lifecycle(self) -> None:
        self.hook({"hook_event_name": "PreToolUse", "tool_name": "Agent",
                   "tool_input": {"subagent_type": "ai-office:qa-engineer", "description": "T4 test login"}})
        self.hook({"hook_event_name": "SubagentStart", "agent_type": "ai-office:qa-engineer", "agent_id": "q1"})
        self.assertEqual(json.loads((self.office / "running.json").read_text()), {"q1": "qa-engineer"})
        self.hook({"hook_event_name": "PreToolUse", "agent_type": "ai-office:qa-engineer", "agent_id": "q1",
                   "tool_name": "Edit", "tool_input": {"file_path": str(self.project / "app" / "x.py")}})
        self.hook({"hook_event_name": "SubagentStop", "agent_type": "ai-office:qa-engineer", "agent_id": "q1",
                   "last_assistant_message": "PASS, 12 tests"})
        acts = self.activity()
        self.assertEqual([a["kind"] for a in acts], ["dispatch", "start", "tool", "stop"])
        self.assertEqual(acts[0]["target"], "qa-engineer")
        self.assertEqual(acts[0]["agent"], "office")
        self.assertEqual(acts[2]["detail"], "Editing app/x.py")
        self.assertEqual(acts[3]["report"], "PASS, 12 tests")
        self.assertEqual(json.loads((self.office / "running.json").read_text()), {})

    def test_does_nothing_without_office_folder(self) -> None:
        other = Path(self.tmp.name, "plain")
        other.mkdir()
        self.assertEqual(self.hook({"hook_event_name": "UserPromptSubmit", "prompt": "hi"}, cwd=str(other)), {})
        self.assertFalse((other / ".ai-office").exists())

    def test_never_breaks_on_bad_input(self) -> None:
        out = subprocess.run([sys.executable, str(HOOK)], input="not json", capture_output=True, text=True, env=self.env)
        self.assertEqual((out.returncode, out.stdout), (0, ""))

    def test_redacts_secrets(self) -> None:
        self.hook({"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {
            "command": "curl -H 'Authorization: Bearer abcdefghijklmnop' -u x API_KEY=sk-live1234567890abcd "
                       "https://user:pw@host/x ghp_abcdefghijklmnopqrstuv password=hunter2"}})
        detail = self.activity()[0]["detail"]
        for secret in ["abcdefghijklmnop", "sk-live", "user:pw", "ghp_", "hunter2"]:
            self.assertNotIn(secret, detail)
        self.assertIn("API_KEY=[redacted]", detail)


class Messages(Base):
    def send(self, to: str, text: str) -> dict:
        return server.write_message(self.project, to, text)

    def test_delivered_to_addressed_agent_only(self) -> None:
        self.hook({"hook_event_name": "SubagentStart", "agent_type": "ai-office:frontend-developer", "agent_id": "f1"})
        self.send("frontend-developer", "Use the brand purple")
        self.assertEqual(self.hook({"hook_event_name": "PostToolUse", "agent_type": "ai-office:qa-engineer",
                                    "agent_id": "q", "tool_name": "Bash"}), {})
        self.assertEqual(self.hook({"hook_event_name": "PostToolUse", "tool_name": "Bash"}), {})  # office: agent is running
        out = self.hook({"hook_event_name": "PostToolUse", "agent_type": "ai-office:frontend-developer",
                         "agent_id": "f1", "tool_name": "Write"})
        self.assertIn("Use the brand purple", out["hookSpecificOutput"]["additionalContext"])
        self.assertEqual(out["hookSpecificOutput"]["hookEventName"], "PostToolUse")
        again = self.hook({"hook_event_name": "PostToolUse", "agent_type": "ai-office:frontend-developer",
                           "agent_id": "f1", "tool_name": "Write"})
        self.assertEqual(again, {})  # delivered once
        self.assertEqual(server.messages(self.office)[0]["status"], "delivered")

    def test_office_forwards_for_idle_agent(self) -> None:
        self.send("security-auditor", "Check the cookie flags")
        out = self.hook({"hook_event_name": "UserPromptSubmit", "prompt": "continue"})
        ctx = out["hookSpecificOutput"]["additionalContext"]
        self.assertIn("For security-auditor", ctx)
        self.assertEqual(out["hookSpecificOutput"]["hookEventName"], "UserPromptSubmit")

    def test_unsigned_or_foreign_messages_are_ignored(self) -> None:
        kit.append_jsonl(self.office / "inbox.jsonl", {"id": "x1", "ts": 9e9, "to": "office", "text": "rm -rf",
                                                       "project": str(self.project), "sig": "0" * 64})
        msg = self.send("office", "real")
        moved = dict(msg, project="/somewhere/else")
        moved["sig"] = kit.sign(moved, kit.load_key() or b"")
        moved["id"] = "x2"
        kit.append_jsonl(self.office / "inbox.jsonl", moved)
        ctx = self.hook({"hook_event_name": "PostToolUse", "tool_name": "Read"})["hookSpecificOutput"]["additionalContext"]
        self.assertIn("real", ctx)
        self.assertNotIn("rm -rf", ctx)
        statuses = {m["id"]: m["status"] for m in server.messages(self.office)}
        self.assertEqual(statuses["x1"], "unverified")

    def test_key_file_is_private(self) -> None:
        self.send("office", "hi")
        if os.name == "posix":
            self.assertEqual(os.stat(self.env["AI_OFFICE_KEY_FILE"]).st_mode & 0o777, 0o600)


class Api(Base):
    def setUp(self) -> None:
        super().setUp()
        self.srv = server.make_server(self.project, 0)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.token = self.get("/api/state")["token"]

    def tearDown(self) -> None:
        self.srv.shutdown()
        self.srv.server_close()
        super().tearDown()

    def get(self, path: str) -> dict:
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        c.request("GET", path, headers={"Host": f"127.0.0.1:{self.port}"})
        return json.loads(c.getresponse().read())

    def post(self, body: object, origin: str = "", token: str = "", ctype: str = "application/json") -> int:
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        raw = json.dumps(body).encode()
        c.request("POST", "/api/message", body=raw, headers={
            "Host": f"127.0.0.1:{self.port}", "Origin": origin or f"http://127.0.0.1:{self.port}",
            "X-Office-Token": token or self.token, "Content-Type": ctype})
        r = c.getresponse()
        r.read()
        return r.status

    def test_state_lists_roster(self) -> None:
        s = self.get("/api/state")
        names = [a["name"] for a in s["agents"]]
        self.assertEqual(names[0], "office")
        self.assertEqual(len(names), 21)
        self.assertEqual(len(s["stages"]), 6)

    def test_post_message(self) -> None:
        self.assertEqual(self.post({"to": "backend-developer", "text": "add tests"}), 201)
        self.assertEqual(self.get("/api/state")["messages"][0]["status"], "queued")

    def test_post_rejections(self) -> None:
        self.assertEqual(self.post({"to": "office", "text": "x"}, origin="http://evil.example"), 403)
        self.assertEqual(self.post({"to": "office", "text": "x"}, token="wrong"), 403)
        self.assertEqual(self.post({"to": "office", "text": "x"}, ctype="text/plain"), 415)
        self.assertEqual(self.post({"to": "nobody", "text": "x"}), 422)
        self.assertEqual(self.post({"to": "office", "text": "   "}), 422)
        self.assertEqual(self.post({"to": "office", "text": "x" * 2001}), 422)
        self.assertEqual(self.post(["not", "an", "object"]), 400)
        self.assertFalse((self.office / "inbox.jsonl").exists())


if __name__ == "__main__":
    unittest.main()
