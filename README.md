# Chessapp Monorepo

**Full module and architecture documentation:** [docs/APP_DOCUMENTATION.md](docs/APP_DOCUMENTATION.md)  
**Reorganization plan (coach-first):** [docs/REORG_PLAN.md](docs/REORG_PLAN.md)  
**Restructured codebase (phases 0–8):** [platform/](platform/) · Web UI: [opening-trainer/](opening-trainer/) ([apps/web/](apps/web/README.md))

Coach-first chess platform: study courses, prep trees, synced games, Stockfish analysis, insights, and an MCP-powered coach — **one API on port 8000**.

```mermaid
flowchart TB
  subgraph ui [Web — Next.js :3000]
    Pages[Coach / Courses / Prep / Games / Gaps]
  end

  subgraph api [Platform API — FastAPI :8000]
    Study[study — courses SRS gaps]
    Prep[prep — repertoire trees]
    Games[games — sync cache]
    Analysis[analysis — Stockfish book structures]
    Insights[insights — reports RAG]
    Coach[coach + agent MCP]
  end

  Pages -->|/opening-api + /analysis-api| api
  Games --> Analysis
  Coach --> Agent[agent tools]
  Agent --> api
```

---

## Repository layout

| Path | Role |
|------|------|
| `platform/` | **Primary API** — games, study, prep, coach, analysis, insights, agent |
| `opening-trainer/` | Next.js UI (proxies to platform on :8000) |
| `apps/web/` | Pointer to `opening-trainer/` until physical move |
| `backend/` | Legacy analyzer (superseded by `platform/packages/analysis`) |
| `frontend/` | Archived standalone UI — see `frontend/ARCHIVED.md` |
| `mcp/` | Legacy MCP entrypoint — superseded by `platform/packages/agent` |
| `opening_service/` | Opening data / API specs (reference) |
| `colab_training/` | ML training notebooks (offline) |

---

## Opening Trainer — what’s built

### Phase 1 — Core study

- **Courses & lines** — JSON-seeded repertoire; chapters, comments, arrows on steps, branching lines.
- **Learn mode** — Step-through lines with expected moves, hints, promotion modal, keyboard shortcuts.
- **Review mode** — Move-level spaced repetition (SM-2 style scheduling in SQLite/Postgres).
- **Lichess book panel** — Master-game stats per position during study (via analyzer API).

### Phase 2 — Depth & practice

- **Chapters** and per-line **default learn depth** (`max_plies`).
- **Read** and **Practice** modes on course pages.
- **PGN export** for courses/lines.
- Course page **depth selector** for how far to train each line.

### Phase 3 — Profile & dashboard

- **Study profiles** — Token-based `client_id` in localStorage (no full auth yet).
- **Dashboard** — Daily goal, streak, 7-day activity chart.
- **Opening gap analysis** — `POST /api/opening/analyze-pgn`: compare a PGN against your repertoire and list where you left book.
- **Account** page for profile/settings.

### Platform games (sync & cache)

- Link **Chess.com** or **Lichess** accounts on **Account**.
- **Sync games** with filters: time class (bullet/blitz/rapid/daily), date range, max games, incremental sync.
- Games stored in trainer DB (`imported_games`); browse on **Games**.
- External clients: `backend/app/services/external/lichess.py`, `chesscom.py`.

### Stockfish integration (via chessapp backend)

- Per-game analysis on **Games → [id]**:
  - Import PGN into chessapp, run Stockfish, tag blunders/mistakes.
  - Interactive board, Lichess-style eval bar, move list, Lichess book per ply.
- **Batch analysis** on Games list:
  - “Analyze up to 20 games” / “Analyze all shown” / “Re-analyze all shown”.
  - Runs in background (**2 games in parallel** by default; configurable).
  - Tracks `analysis_complete` so partially imported games are not skipped.
- Optional **Run Stockfish after sync** on Account.

Next.js proxies (both → platform `:8000`):

- `/opening-api` → courses, prep, profile, coach, games sync
- `/analysis-api` → `/api/analysis/*` (Stockfish, Lichess book, structures)

Key trainer files:

- `opening-trainer/backend/app/services/chessapp_client.py` — HTTP client for analyzer
- `opening-trainer/backend/app/services/game_analysis.py` — import + analyze orchestration
- `opening-trainer/backend/app/services/analysis_jobs.py` — single-game and batch background jobs
- `opening-trainer/components/GameStockfishAnalysis.tsx` — game review UI

---

## Chessapp Analyzer — what’s built

- **PGN import** — `POST /api/games/import` → positions in Postgres.
- **Stockfish** — `POST /api/games/{id}/analyze` (requires `STOCKFISH_PATH`).
- **Move quality** — Blunder / mistake / inaccuracy tags after analysis.
- **Game detail** — `GET /api/games/{id}` with evals, best moves, themes; optional `enrich_opening=false` for faster fetches.
- **Lichess opening book** — `GET /api/opening?position=...` (optional `LICHESS_TOKEN` for explorer API).
- **Connected accounts** — Lichess/Chess.com sync into chessapp Postgres (separate from trainer sync).
- **Tactical themes** — ChessGrammar POST `/extract` on pre-move FENs for engine-flagged moves only.
- Standalone UI in `frontend/` (`GameAnalysisView`, eval bar, move list).

---

## Running locally

**Two processes:** platform API (`8000`) + Next.js UI (`3000`).

### 1. Platform API (port 8000)

```bash
cd platform
python3 -m venv .venv && source .venv/bin/activate
pip install -e .
cp .env.example .env
./scripts/run-api.sh
```

Set `STOCKFISH_PATH` and `OPENAI_API_KEY` in `.env` for game analysis and coach.

### 2. Web UI (port 3000)

```bash
cd opening-trainer
npm install
cp .env.local.example .env.local
npm run dev
```

```env
OPENING_API_URL=http://127.0.0.1:8000
ANALYSIS_API_URL=http://127.0.0.1:8000
```

Legacy `backend/` and `opening-trainer/backend/` are not required for normal dev.

---

## Main user flows

| Flow | Where |
|------|--------|
| Study a repertoire line | Home → Course → Train |
| Daily review | Dashboard → Review |
| Compare game vs repertoire | Gaps (paste PGN or `?game=id` from cached games) |
| Sync online games | Account → link platform → Sync |
| Analyze one game with Stockfish | Games → game → Run Stockfish analysis |
| Analyze many games | Games → Analyze up to 20 / Analyze all shown |
| Admin: edit courses | `/admin` (requires admin API key in UI) |

---

## Data model (trainer) — highlights

- `study_profiles`, `study_settings`, `study_daily_logs` — SRS and dashboard.
- `platform_accounts`, `imported_games` — synced games per `client_id`.
- `imported_games.analysis_game_id` — link to chessapp `games.id`.
- `imported_games.analysis_complete` — true when Stockfish finished all plies.

---

## API quick reference (trainer)

| Endpoint | Purpose |
|----------|---------|
| `GET /api/profile/games` | List cached games |
| `GET /api/profile/games/{id}` | Game detail + PGN |
| `POST /api/profile/games/{id}/analyze` | Start single-game Stockfish job |
| `GET /api/profile/games/{id}/analysis` | Poll analysis status / payload |
| `POST /api/profile/games/analyze-batch` | Queue batch analysis |
| `GET /api/profile/games/analysis-batch` | Batch progress |
| `POST /api/profile/platforms/{id}/sync` | Sync from Lichess/Chess.com |
| `POST /api/opening/analyze-pgn` | Repertoire gap report |

---

## Known limitations

- **No unified login** — Trainer uses anonymous `client_id`; chessapp uses numeric `user_id` (default `1`).
- **Batch jobs are in-process** — Restarting the trainer API cancels a running batch; fine for local dev.
- **Stockfish is CPU-heavy** — Long games take minutes; batch runs 2 at a time by default.
- **Two frontends** — `opening-trainer` is the active product UI; `frontend/` is the legacy analyzer UI.

---

## Suggested next steps (not implemented)

- **Game-driven study loop** — Games → Gaps → Train with one click; dashboard opening stats.
- **Mistake-driven training** — Jump to blunders from analysis; train similar positions.
- **Creator platform** — Tree editor, media per move, public courses.
- **Unify identity** — Single user across trainer and chessapp Postgres.

---

## License

Private / in development — add license as needed.
