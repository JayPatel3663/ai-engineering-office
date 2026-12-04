"""Shared helpers for the AI Office activity hook and dashboard. Standard library only.

Files in <project>/.ai-office/:
  activity.jsonl   what each agent is doing (written by hooks/activity.py)
  inbox.jsonl      messages the CEO sent from the dashboard (signed)
  delivered.jsonl  which messages reached which agent
  running.json     subagents running right now
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

ACTIVITY_MAX = 4_000_000  # trim the activity log to half when it passes this
PREFIX = "ai-office:"

_TOKENS = re.compile(
    r"\b(?:sk|pk|rk)-[A-Za-z0-9_-]{12,}"
    r"|\b(?:ghp|gho|ghs|ghu|github_pat)_[A-Za-z0-9_]{12,}"
    r"|\bAKIA[0-9A-Z]{16}\b"
    r"|\bxox[abprs]-[A-Za-z0-9-]{10,}"
    r"|(?i:\b(?:bearer|basic)\s+[A-Za-z0-9._~+/=-]{8,})"
)
_ASSIGN = re.compile(r"(?i)\b([\w-]*(?:password|passwd|secret|token|api[_-]?key)[\w-]*)(\s*[=:]\s*)\S+")
_URL_CREDS = re.compile(r"://[^/\s:@]+:[^/\s@]+@")


def redact(text: str, limit: int = 160) -> str:
    """One line, likely secrets replaced, at most `limit` characters."""
    text = " ".join(str(text).split())
    text = _TOKENS.sub("[redacted]", text)
    text = _ASSIGN.sub(r"\1\2[redacted]", text)
    text = _URL_CREDS.sub("://[redacted]@", text)
    return text if len(text) <= limit else text[: limit - 1] + "…"


def short_agent(agent_type: Optional[str]) -> str:
    if not agent_type:
        return "office"
    return agent_type[len(PREFIX):] if agent_type.startswith(PREFIX) else agent_type


def find_office(cwd: str) -> Optional[Path]:
    """The nearest .ai-office/ folder at or above cwd (at most 6 levels up)."""
    p = Path(cwd or os.getcwd()).resolve()
    for _ in range(7):
        if (p / ".ai-office").is_dir():
            return p / ".ai-office"
        if p.parent == p:
            break
        p = p.parent
    return None


def append_jsonl(path: Path, obj: Dict[str, Any]) -> None:
    line = (json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8")
    fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    try:
        os.write(fd, line)
    finally:
        os.close(fd)


def read_jsonl(path: Path, max_bytes: int = 512_000) -> List[Dict[str, Any]]:
    """Parse the last max_bytes of a JSON-lines file, skipping broken lines."""
    try:
        with path.open("rb") as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            f.seek(max(0, size - max_bytes))
            raw = f.read()
    except OSError:
        return []
    lines = raw.split(b"\n")
    if size > max_bytes:
        lines = lines[1:]  # first line is probably cut
    out = []
    for line in lines:
        try:
            obj = json.loads(line)
        except ValueError:
            continue
        if isinstance(obj, dict):
            out.append(obj)
    return out


def trim(path: Path, limit: int = ACTIVITY_MAX) -> None:
    try:
        if path.stat().st_size <= limit:
            return
        data = path.read_bytes()[-limit // 2:]
        cut = data.find(b"\n")
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(data[cut + 1:])
        os.replace(tmp, path)
    except OSError:
        pass


# Inbox messages are signed with a key kept outside the project, so a cloned repo
# can't ship a fake "message from the CEO" that the hook would deliver.
def key_path() -> Path:
    return Path(os.environ.get("AI_OFFICE_KEY_FILE") or Path.home() / ".claude" / "ai-office" / "inbox.key")


def load_key(create: bool = False) -> Optional[bytes]:
    p = key_path()
    try:
        return bytes.fromhex(p.read_text().strip())
    except (OSError, ValueError):
        if not create:
            return None
    p.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(str(p), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(secrets.token_hex(32))
    return bytes.fromhex(p.read_text().strip())


def _payload(msg: Dict[str, Any]) -> bytes:
    return json.dumps([msg.get("id"), msg.get("ts"), msg.get("to"), msg.get("text"), msg.get("project")],
                      ensure_ascii=False).encode("utf-8")


def sign(msg: Dict[str, Any], key: bytes) -> str:
    return hmac.new(key, _payload(msg), hashlib.sha256).hexdigest()


def verify(msg: Dict[str, Any], key: Optional[bytes]) -> bool:
    return bool(key) and hmac.compare_digest(str(msg.get("sig", "")), sign(msg, key))  # type: ignore[arg-type]


# ---------- approval lock ----------
# Until the CEO's own prompt says "go" (or similar), edits outside .ai-office/ ask the CEO.
# Only a prompt the CEO typed can unlock it (UserPromptSubmit), and it relocks when the turn ends.
APPROVAL_TTL = 6 * 3600
_WORDS = r"go|go ahead|yes|yep|yeah|approve|approved|ok|okay|proceed|do it|lgtm|ship it|sounds good|looks good|confirm|confirmed"
_APPROVE = re.compile(rf"(?<![\w'])({_WORDS})(?![\w'])", re.IGNORECASE)
_NEGATED = re.compile(rf"\b(don'?t|do not|not|no|never|wait|stop|hold|before)\s+(\w+\s+)?({_WORDS})\b", re.IGNORECASE)
_ONE_SHOT = re.compile(r"\b(go ahead without asking|no need to ask|don'?t ask|without asking|just do it)\b", re.IGNORECASE)


def is_approval(prompt: str) -> bool:
    text = " ".join(str(prompt).split())
    if _ONE_SHOT.search(text):
        return True
    if len(text) > 300 or _NEGATED.search(text):
        return False
    return bool(_APPROVE.search(text))


def config(office: Path) -> Dict[str, Any]:
    try:
        data = json.loads((office / "config.json").read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def strict(office: Path) -> bool:
    return config(office).get("approval", "strict") != "off"


def approved(office: Path) -> bool:
    try:
        data = json.loads((office / "approval.json").read_text())
        return time.time() - float(data.get("ts", 0)) < APPROVAL_TTL
    except (OSError, ValueError, AttributeError):
        return False


def set_approval(office: Path) -> None:
    (office / "approval.json").write_text(json.dumps({"ts": time.time()}))


def clear_approval(office: Path) -> None:
    try:
        (office / "approval.json").unlink()
    except OSError:
        pass
