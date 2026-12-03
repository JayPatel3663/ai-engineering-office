#!/usr/bin/env bash
# Reproducible, pinned gstack install (user scope: gstack only supports ~/.claude/skills/gstack).
# Reviewed: docs/skills-and-plugins.md. Bump GSTACK_TAG only after reviewing the upstream diff.
set -euo pipefail
GSTACK_TAG="v1.106.5.0"
GSTACK_COMMIT="6749a1b"
DEST="$HOME/.claude/skills/gstack"
if [ ! -d "$DEST/.git" ]; then
  git clone --single-branch --depth 1 --branch "$GSTACK_TAG" https://github.com/garrytan/gstack.git "$DEST"
fi
actual=$(git -C "$DEST" rev-parse --short=7 HEAD)
[ "$actual" = "$GSTACK_COMMIT" ] || { echo "gstack at $actual, expected $GSTACK_COMMIT; refusing" >&2; exit 1; }
# Privacy settings BEFORE setup (MASTER_BUILD Addendum §4.8): no telemetry, no update pings,
# no code sent to a second model provider.
"$DEST/bin/gstack-config" set telemetry off
"$DEST/bin/gstack-config" set update_check false
"$DEST/bin/gstack-config" set codex_reviews disabled
# Core-10 skills; keeps destructive-guard + skill-contract + timeline hooks; skips question-logging hooks.
(cd "$DEST" && ./setup --no-plan-tune-hooks)
