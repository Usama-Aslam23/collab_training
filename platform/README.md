# Chessapp Platform (restructured root)

Monorepo root for Phases **0–8** of [REORG_PLAN.md](../docs/REORG_PLAN.md). Legacy `backend/`, `opening-trainer/backend/`, and `mcp/` are superseded for product flows.

## Layout

```
platform/
  packages/chessapp/
    api/        # FastAPI compositor (entry: chessapp.api.main:app)
    shared/     # config, database
    games/      # sync, imported_games, analysis jobs
    study/      # courses, SRS, gaps, admin, profile dashboard
    prep/       # prep lines, trees, PGN
    coach/      # chat sessions, board context
    agent/      # MCP + in-process coach tool loop
    analysis/   # Stockfish, PGN pipeline, structures
    insights/   # intelligence, opening-theory RAG
  services/api/ # reserved (API lives under packages/chessapp/api)
  data/         # SQLite default + courses.json seed
  tests/        # smoke tests
```

## Database

Before the platform merge, **opening-trainer** and **chess analysis** used **separate databases** (trainer SQLite/Postgres + `chess_app` Postgres over HTTP). Platform stores study, imported games, and Stockfish results in **one** `DATABASE_URL`.

| Setup | When to use |
|-------|-------------|
| `postgresql://…/chess_app` | Match legacy `backend/.env` — best for analysis workloads |
| `sqlite:///./data/platform.db` | Quick local smoke tests; one game pipeline writer at a time |

## Run locally

```bash
cd platform
python3 -m venv .venv && source .venv/bin/activate
pip install -e .
cp .env.example .env
# Optional: point DATABASE_URL at your existing chess_app Postgres (see backend/.env)
./scripts/run-api.sh   # port 8000
```

Web UI: [opening-trainer/](../opening-trainer/) — see [apps/web/README.md](../apps/web/README.md).

## API map

| Area | Prefix | Legacy alias |
|------|--------|--------------|
| Courses / SRS / gaps | `/api/courses`, `/api/opening/*` | — |
| Study profile | `/api/profile/register`, `/dashboard` | — |
| Prep | `/api/prep/*` | — |
| Coach | `/api/coach/*` | `/api/chat/*` |
| Synced games | `/api/games/*` | `/api/profile/games/*`, `/api/profile/platforms/*` |
| Intelligence | `/api/insights/*` | `/api/profile/intelligence/*` |
| Opening theory RAG | `GET /api/insights/opening-theory/search?q=` | coach `search_opening_theory` tool |
| Engine / PGN | `/api/analysis/games/*` | — |
| FEN | `/api/analysis/fen` | — |
| Opening book | `/api/analysis/opening` | — |
| Structures | `/api/analysis/structure/analyze` | — |

## Phases

| Phase | Status |
|-------|--------|
| 0–3 | Scaffold, games, analysis, insights |
| 4–5 | prep, coach, agent |
| 6 | study package, web proxies → :8000, `apps/web` pointer |
| 7 | courses/gaps behavior unchanged (deferred deeper moves) |
| 8 | in-process analysis, smoke tests, CI workflow |

## Tests

```bash
cd platform && pytest tests/ -q
```

## MCP

```bash
export PYTHONPATH="packages"
python -m chessapp.agent
```
