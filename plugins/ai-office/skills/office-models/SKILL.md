---
name: office-models
description: Show or change which model and effort level each AI Office agent uses in this project, or apply a preset (economy, balanced, quality). Use for "office models", "cheaper models", "use opus for review", "/ai-office:office-models".
argument-hint: "[economy | balanced | quality | <agent> <haiku|sonnet|opus> [low|medium|high|xhigh|max]]"
---

Run exactly this and show the CEO its output. Add nothing else:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/tools/models.py" $ARGUMENTS
```

If it fails, show the error line. Don't edit any agent file. Overrides live in `.ai-office/models.json`, and the office passes them in each Agent call.
