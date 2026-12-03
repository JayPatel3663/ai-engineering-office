# AI Engineering Office

A multi-agent software engineering office run through Claude Code. A human CEO approves; specialist agents plan, build, review, test and secure the work. A control plane records every task, approval and piece of evidence.

**Status:** Phase 1 in progress. See [`docs/IMPLEMENTATION_STATUS.md`](docs/IMPLEMENTATION_STATUS.md). Only what's listed there as VERIFIED works.

## Layout
| Path | What |
|---|---|
| `MASTER_BUILD.md` | The build specification |
| `docs/` | Phase 0 audit, architecture, threat model, agent roster, backlog, decisions, risks, toolchain register |
| `backend/` | Control plane API (FastAPI, SQLAlchemy, Alembic) |
| `docker-compose.yml` | Local stack (PostgreSQL + API), bound to 127.0.0.1 |
| `.claude/`, `.mcp.json`, `skills-lock.json` | Pinned Claude Code plugins, skills, MCP (see `docs/skills-and-plugins.md`) |
| `scripts/` | Toolchain installers and verification scripts |

## Run locally
```bash
cp .env.example .env        # then set POSTGRES_PASSWORD to a long random value
docker compose up -d --build
curl http://127.0.0.1:8000/healthz
```

## Develop the backend
```bash
cd backend
uv sync
uv run pytest
```

## Toolchain
Project-scoped plugins and skills load automatically in Claude Code. gstack is user-scoped: run `scripts/install-gstack.sh` once per machine.
