#!/usr/bin/env python3
"""Show or set which model and effort each AI Office agent uses in this project.

  models.py                      show the table
  models.py economy|balanced|quality   apply a preset
  models.py <agent> <model> [effort]   set one agent (model: haiku|sonnet|opus|inherit)
  models.py reset                same as balanced (plugin defaults)

Overrides live in .ai-office/models.json; the office passes them in each Agent call.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Dict, Optional

PLUGIN = Path(__file__).resolve().parents[1]
MODELS = ["haiku", "sonnet", "opus", "inherit"]
EFFORTS = ["low", "medium", "high", "xhigh", "max"]

PRESETS: Dict[str, Dict[str, Dict[str, str]]] = {
    # Cheapest that still works: Haiku for bookkeeping, Sonnet low/medium for real work.
    "economy": {
        **{a: {"model": "haiku", "effort": "low"} for a in [
            "project-manager", "release-manager", "documentation-writer", "technical-researcher",
            "business-analyst", "qa-engineer", "code-simplifier"]},
        **{a: {"model": "sonnet", "effort": "low"} for a in [
            "frontend-developer", "backend-developer", "database-developer", "integration-engineer",
            "devops-engineer", "support-engineer", "performance-engineer", "product-manager", "operations-director"]},
        **{a: {"model": "sonnet", "effort": "medium"} for a in [
            "code-reviewer", "solution-architect", "database-architect"]},
        "security-auditor": {"model": "sonnet", "effort": "high"},
    },
    "balanced": {},  # the defaults in each agent file
    # Best results: Opus where judgment matters, Sonnet high for builders.
    "quality": {
        **{a: {"model": "sonnet", "effort": "high"} for a in [
            "frontend-developer", "backend-developer", "database-developer", "integration-engineer",
            "devops-engineer", "support-engineer", "performance-engineer", "qa-engineer", "code-simplifier",
            "technical-researcher", "business-analyst", "product-manager"]},
        **{a: {"model": "opus", "effort": "high"} for a in [
            "code-reviewer", "operations-director", "solution-architect", "database-architect"]},
        "security-auditor": {"model": "opus", "effort": "xhigh"},
        **{a: {"model": "sonnet", "effort": "medium"} for a in [
            "project-manager", "release-manager", "documentation-writer"]},
    },
}


def defaults() -> Dict[str, Dict[str, str]]:
    out = {}
    for f in sorted((PLUGIN / "agents").glob("*.md")):
        fm = re.match(r"^---\n(.*?)\n---", f.read_text(), re.S)
        meta = dict(re.findall(r"^(\w+):\s*(.*)$", fm.group(1), re.M)) if fm else {}
        out[meta.get("name", f.stem)] = {"model": meta.get("model", "inherit"), "effort": meta.get("effort", "")}
    return out


def office_dir() -> Path:
    p = Path.cwd()
    for q in [p, *p.parents]:
        if (q / ".ai-office").is_dir():
            return q / ".ai-office"
    return p / ".ai-office"


def load(office: Path) -> Dict[str, Dict[str, str]]:
    try:
        data = json.loads((office / "models.json").read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save(office: Path, data: Dict[str, Dict[str, str]]) -> None:
    office.mkdir(exist_ok=True)
    if data:
        (office / "models.json").write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
    else:
        (office / "models.json").unlink(missing_ok=True)


def table(office: Path) -> str:
    base, over = defaults(), load(office)
    rows = ["| Agent | Model | Effort | |", "|---|---|---|---|"]
    for name, d in base.items():
        o = over.get(name, {})
        rows.append(f"| {name} | {o.get('model', d['model'])} | {o.get('effort', d['effort']) or 'default'} | "
                    f"{'custom' if o else 'default'} |")
    return "\n".join(rows)


def main(argv: list) -> int:
    office = office_dir()
    base = defaults()
    msg: Optional[str] = None
    if argv:
        cmd = argv[0].lower()
        if cmd in PRESETS or cmd == "reset":
            save(office, dict(PRESETS.get(cmd, {})))
            msg = f"Applied preset: {cmd}."
        elif cmd in base:
            if len(argv) < 2 or argv[1].lower() not in MODELS:
                print(f"Model must be one of: {', '.join(MODELS)}", file=sys.stderr)
                return 2
            entry = {"model": argv[1].lower()}
            if len(argv) > 2:
                if argv[2].lower() not in EFFORTS:
                    print(f"Effort must be one of: {', '.join(EFFORTS)}", file=sys.stderr)
                    return 2
                entry["effort"] = argv[2].lower()
            data = load(office)
            data[cmd] = entry
            save(office, data)
            msg = f"Set {cmd} to {entry['model']}" + (f" / {entry['effort']}" if "effort" in entry else "") + "."
        else:
            print(f"Unknown agent or preset: {argv[0]}. Presets: economy, balanced, quality.", file=sys.stderr)
            return 2
    if msg:
        print(msg)
    print(table(office))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
