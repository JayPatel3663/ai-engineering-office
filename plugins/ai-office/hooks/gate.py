#!/usr/bin/env python3
"""AI Office approval gate (PreToolUse hook).

Reads the tool call as JSON on stdin and prints a permission decision:
- "deny": never allowed (wiping a disk or home folder, piping a download into a shell).
- "ask":  the CEO must approve in the chat (push, deploy, publish, destructive data or git ops,
          reading or editing secret files).
- nothing: the call proceeds through Claude Code's normal permission rules.

Fails closed: if the input cannot be read, it asks instead of allowing. Standard library only.
"""

import json
import re
import sys

I = re.IGNORECASE

DENY = [
    (r"\brm\s+(-[a-z]*\s+)*-[a-z]*[rf][a-z]*\s+(-[a-z]+\s+)*(/|~|\$HOME|/\*)(\s|$|;|&)", "deletes / or the home folder"),
    (r"\b(curl|wget)\b[^|;&]*\|\s*(sudo\s+)?(ba|z|da)?sh\b", "pipes a download into a shell"),
    (r"\bmkfs(\.\w+)?\b|\bdd\b[^;&|]*\bof=/dev/(sd|nvme|disk|hd)", "overwrites a disk"),
    (r":\(\)\s*\{\s*:\|:&\s*\};:", "fork bomb"),
]

ASK = [
    (r"\bgit\s+push\b", "git push"),
    (r"\bgit\s+reset\s+--hard\b", "git reset --hard"),
    (r"\bgit\s+clean\s+-[a-z]*f", "git clean -f"),
    (r"\bgit\s+branch\s+-D\b", "git branch -D"),
    (r"\bgit\s+(checkout|restore)\s+(--\s+)?\.(\s|$)", "discards all local changes"),
    (r"\bgit\s+(filter-branch|filter-repo)\b|\bgit\s+rebase\b", "rewrites git history"),
    (r"\brm\s+(-[a-z]*\s+)*-[a-z]*r", "recursive delete"),
    (r"\b(drop\s+(table|database|schema)|truncate\s+table|truncate\s+\w+\s*;)", "destructive SQL"),
    (r"\bdelete\s+from\s+\w+\s*(;|$|\")", "DELETE without WHERE"),
    (r"\b(npm|pnpm|yarn|bun)\s+publish\b|\btwine\s+upload\b|\b(cargo|uv|poetry)\s+publish\b|\bgem\s+push\b", "publishes a package"),
    (r"\b(wrangler|npx\s+wrangler)\s+(deploy|publish)\b|\b(vercel|netlify)\b.*(\bdeploy\b|--prod\b)|\b(fly|flyctl|firebase)\s+deploy\b", "deploys"),
    (r"\b(kubectl\s+(apply|delete|rollout)|helm\s+(install|upgrade|uninstall)|terraform\s+(apply|destroy)|pulumi\s+up)\b", "changes infrastructure"),
    (r"\bdocker\s+push\b|\bheroku\b", "pushes to a registry or host"),
    (r"\b(aws|gcloud|az)\s+\w+", "cloud CLI"),
    (r"\bgh\s+(pr\s+merge|release\s+create|repo\s+(delete|edit)|secret\s+set)\b", "GitHub action outside the repo"),
    (r"\bsudo\b", "sudo"),
    (r"\bchmod\s+(-R\s+)?777\b", "chmod 777"),
    (r"\bprintenv\b|\benv\s*$|\bcat\s+[^;&|]*\.env(?![\w.-])", "prints secrets"),
]

SECRET_FILE = re.compile(
    r"(^|/)(\.env(\.(?!example$)[\w.-]+)?|id_(rsa|ed25519|ecdsa)|[^/]*\.(pem|key|p12|pfx)|credentials(\.json)?|\.npmrc|\.pypirc)$",
    I,
)


def decide(event: dict) -> tuple[str, str] | None:
    tool = event.get("tool_name", "")
    inp = event.get("tool_input") or {}
    if tool == "Bash":
        cmd = str(inp.get("command", ""))
        for pattern, why in DENY:
            if re.search(pattern, cmd, I):
                return "deny", f"AI Office gate: blocked, {why}. Never allowed."
        for pattern, why in ASK:
            if re.search(pattern, cmd, I):
                return "ask", f"AI Office gate: CEO approval needed ({why})."
        return None
    path = str(inp.get("file_path") or inp.get("notebook_path") or "")
    if path and SECRET_FILE.search(path):
        return "ask", f"AI Office gate: CEO approval needed (edits secret file {path})."
    return None


def main() -> int:
    try:
        event = json.load(sys.stdin)
        result = decide(event)
    except Exception as e:  # fail closed
        result = ("ask", f"AI Office gate: could not read the tool call ({type(e).__name__}).")
    if result:
        decision, reason = result
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": decision,
            "permissionDecisionReason": reason,
        }}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
