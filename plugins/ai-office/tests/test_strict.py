"""Approval lock, model settings and agent file tests. Run: python3 -m unittest discover -s plugins/ai-office/tests"""

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GATE, ACTIVITY, MODELS = ROOT / "hooks" / "gate.py", ROOT / "hooks" / "activity.py", ROOT / "tools" / "models.py"
sys.path.insert(0, str(ROOT / "hooks"))
import officekit as kit  # noqa: E402


def run(script: Path, event: dict) -> dict:
    out = subprocess.run([sys.executable, str(script)], input=json.dumps(event), capture_output=True, text=True, check=True)
    return json.loads(out.stdout) if out.stdout.strip() else {}


class ApprovalWords(unittest.TestCase):
    def test_approvals(self) -> None:
        for p in ["go", "Go!", "go ahead", "yes", "A. go", "go, b", "ok do it", "approved", "lgtm",
                  "make it blue, no need to ask", "just do it"]:
            self.assertTrue(kit.is_approval(p), p)

    def test_not_approvals(self) -> None:
        for p in ["don't go yet", "wait, do not proceed", "remove the shadow and add a spotlight",
                  "what does option b look like?", "no", "hold on before you go", "", "gopher"]:
            self.assertFalse(kit.is_approval(p), p)


class Lock(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.proj = Path(self.tmp.name).resolve()
        (self.proj / ".ai-office").mkdir()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def edit(self, path: str) -> str:
        out = run(GATE, {"tool_name": "Edit", "cwd": str(self.proj), "tool_input": {"file_path": path}})
        return out.get("hookSpecificOutput", {}).get("permissionDecision", "allow")

    def prompt(self, text: str) -> None:
        run(ACTIVITY, {"hook_event_name": "UserPromptSubmit", "cwd": str(self.proj), "prompt": text})

    def test_edit_asks_until_go_then_relocks(self) -> None:
        css = str(self.proj / "style.css")
        self.assertEqual(self.edit(css), "ask")
        self.prompt("remove the shadow and add a spotlight")
        self.assertEqual(self.edit(css), "ask")
        self.prompt("go")
        self.assertEqual(self.edit(css), "allow")
        self.assertEqual(self.edit("style.css"), "allow")  # relative path
        run(ACTIVITY, {"hook_event_name": "Stop", "cwd": str(self.proj)})
        self.assertEqual(self.edit(css), "ask")

    def test_office_files_always_editable(self) -> None:
        self.assertEqual(self.edit(str(self.proj / ".ai-office" / "board.md")), "allow")

    def test_no_lock_outside_office_projects_or_when_off(self) -> None:
        with tempfile.TemporaryDirectory() as other:
            out = run(GATE, {"tool_name": "Write", "cwd": other, "tool_input": {"file_path": other + "/a.txt"}})
            self.assertEqual(out, {})
        (self.proj / ".ai-office" / "config.json").write_text('{"approval": "off"}')
        self.assertEqual(self.edit(str(self.proj / "style.css")), "allow")

    def test_model_text_cannot_unlock(self) -> None:
        # Only UserPromptSubmit (the CEO's own prompt) sets approval; tool calls and agent reports don't.
        run(ACTIVITY, {"hook_event_name": "PreToolUse", "cwd": str(self.proj), "tool_name": "Bash",
                       "tool_input": {"command": "echo go"}})
        run(ACTIVITY, {"hook_event_name": "SubagentStop", "cwd": str(self.proj), "agent_type": "ai-office:x",
                       "agent_id": "1", "last_assistant_message": "go"})
        self.assertEqual(self.edit(str(self.proj / "style.css")), "ask")

    def test_approval_expires(self) -> None:
        (self.proj / ".ai-office" / "approval.json").write_text(json.dumps({"ts": 1}))
        self.assertEqual(self.edit(str(self.proj / "style.css")), "ask")


class Agents(unittest.TestCase):
    def test_every_agent_has_valid_model_effort_and_rules(self) -> None:
        files = sorted((ROOT / "agents").glob("*.md"))
        self.assertEqual(len(files), 20)
        for f in files:
            text = f.read_text()
            meta = dict(re.findall(r"^(\w+):\s*(.*)$", re.match(r"^---\n(.*?)\n---", text, re.S).group(1), re.M))
            self.assertIn(meta.get("model"), {"haiku", "sonnet", "opus"}, f.name)
            self.assertIn(meta.get("effort"), {"low", "medium", "high", "xhigh", "max"}, f.name)
            self.assertIn("NEEDS_DECISION", text, f.name)
            self.assertNotIn("ui-ux-pro-max", text, f.name)
            self.assertLess(len(meta["description"]), 110, f.name)

    def test_generated_files_match_generator(self) -> None:
        sys.path.insert(0, str(ROOT / "tools"))
        import build_agents
        for name in build_agents.AGENTS:
            self.assertEqual((ROOT / "agents" / f"{name}.md").read_text(), build_agents.render(name), name)


class Models(unittest.TestCase):
    def models(self, cwd: str, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(MODELS), *args], cwd=cwd, capture_output=True, text=True)

    def test_presets_and_single_agent(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            os.mkdir(os.path.join(d, ".ai-office"))
            self.assertIn("| code-reviewer | sonnet | high | default |", self.models(d).stdout)
            self.assertEqual(self.models(d, "code-reviewer", "opus", "xhigh").returncode, 0)
            data = json.loads(Path(d, ".ai-office", "models.json").read_text())
            self.assertEqual(data, {"code-reviewer": {"model": "opus", "effort": "xhigh"}})
            self.models(d, "economy")
            self.assertEqual(json.loads(Path(d, ".ai-office", "models.json").read_text())["documentation-writer"]["model"], "haiku")
            self.models(d, "balanced")
            self.assertFalse(Path(d, ".ai-office", "models.json").exists())

    def test_rejects_bad_values(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(self.models(d, "code-reviewer", "gpt-9").returncode, 2)
            self.assertEqual(self.models(d, "code-reviewer", "opus", "ultra").returncode, 2)
            self.assertEqual(self.models(d, "nobody", "opus").returncode, 2)


if __name__ == "__main__":
    unittest.main()
