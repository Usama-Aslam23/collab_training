# Chessapp — Application Documentation

This document describes everything built in the chessapp monorepo: how the system works, what each module does, how they connect, and what features exist today.

For a shorter runbook (ports, env vars, quick start), see the root [README.md](../README.md).

> **May 2026 reorg:** Product APIs are consolidated in [`platform/`](../platform/) on **port 8000** (study, prep, games, coach, analysis, insights, agent). The sections below still describe legacy layout where useful; prefer [platform/README.md](../platform/README.md) and [REORG_PLAN.md](./REORG_PLAN.md) for current architecture.

---

## Table of contents

1. [Product overview](#1-product-overview)
2. [System architecture](#2-system-architecture)
3. [How the app runs locally](#3-how-the-app-runs-locally)
4. [Opening Trainer (main product)](#4-opening-trainer-main-product)
5. [Chessapp Analyzer](#5-chessapp-analyzer)
6. [MCP agent layer](#6-mcp-agent-layer)
7. [Opening theory RAG](#7-opening-theory-rag)
8. [Pawn structure library (`chess_structure`)](#8-pawn-structure-library-chess_structure)
9. [ML training track](#9-ml-training-track)
10. [Shared UI and frontends](#10-shared-ui-and-frontends)
11. [Data stores and models](#11-data-stores-and-models)
12. [End-to-end flows](#12-end-to-end-flows)
13. [Testing](#13-testing)
14. [Configuration reference](#14-configuration-reference)
15. [Known limitations and roadmap](#15-known-limitations-and-roadmap)

---

## 1. Product overview

Chessapp is a **chess study and analysis workspace** with two cooperating products plus supporting libraries:

| Product / package | Role | Default port |
|-------------------|------|--------------|
| **Opening Trainer** | Chessable-style repertoire study, SRS, game sync, gaps, prep lines, AI coach | UI `:3000`, API `:8000` |
| **Chessapp Analyzer** | Stockfish analysis, move quality, Lichess opening book, tactical motifs | API `:8001` |
| **MCP server** | Exposes both APIs + opening theory to Cursor/agents | stdio (no HTTP port) |
| **opening-theory** | Wikibooks-based opening knowledge retrieval | Library (no server) |
| **chess_structure** | FEN-based pawn structure detection | Library (no server) |
| **training** | Offline tactical motif classifier training | Scripts only |

**Strategic direction** (from `Execution_doc.md`): evolve from “analyze this game” to a **chat-driven improvement platform** where an LLM orchestrates deterministic chess backends (Stockfish, gap analysis, motifs, opening RAG) via MCP tools — the model explains and plans; the backend decides what is correct.

---

## 2. System architecture

```mermaid
flowchart TB
  subgraph clients [Clients]
    OT_UI[Opening Trainer UI\nNext.js :3000]
    LEG_UI[Legacy Analyzer UI\nfrontend/ :3001]
    CURSOR[Cursor / Claude\nMCP client]
  end

  subgraph trainer [Opening Trainer API :8000]
    TR_ROUTERS[Routers: public, profile,\nplatforms, prep, chat,\nintelligence, admin]
    TR_SVC[Services: SRS, gaps,\nsync, chessapp_client,\ncoach_chat, intelligence]
    TR_DB[(Postgres / SQLite\ntrainer DB)]
  end

  subgraph analyzer [Chessapp Analyzer API :8001]
    AN_ROUTERS[API: games, analyze,\nopening, themes,\nconnected_accounts]
    AN_SVC[Services: Stockfish pool,\nPGN ingestion, move quality,\ngame_insights, ChessGrammar]
    AN_DB[(Postgres\nchessapp DB)]
  end

  subgraph libs [Libraries — not on HTTP path]
    OT_RAG[opening-theory\nhybrid search]
    CS[chess_structure\nclassifiers]
    ML[training/\nPyTorch motifs]
  end

  subgraph external [External]
    SF[Stockfish UCI]
    LIC[Lichess APIs]
    CC[Chess.com APIs]
    CG[ChessGrammar API]
    OAI[OpenAI API]
  end

  OT_UI -->|/opening-api| TR_ROUTERS
  OT_UI -->|/analysis-api| AN_ROUTERS
  LEG_UI --> AN_ROUTERS
  CURSOR --> MCP[MCP chessapp_mcp]
  MCP --> TR_ROUTERS
  MCP --> AN_ROUTERS
  MCP --> OT_RAG
  TR_ROUTERS --> TR_SVC --> TR_DB
  TR_SVC -->|HTTP| AN_ROUTERS
  TR_SVC -->|imports chat| MCP
  AN_ROUTERS --> AN_SVC --> AN_DB
  AN_SVC --> SF
  AN_SVC --> LIC
  AN_SVC --> CC
  AN_SVC --> CG
  AN_SVC -.->|optional| ML
  TR_SVC --> OAI
  MCP --> OAI
  CS -.->|not wired yet| TR_SVC
  CS -.-> AN_SVC
```

### Integration summary

| From | To | Mechanism |
|------|-----|-----------|
| Opening Trainer UI | Trainer API | Next.js rewrite `/opening-api` → `:8000` |
| Opening Trainer UI | Analyzer API | Next.js rewrite `/analysis-api` → `:8001` |
| Trainer backend | Analyzer | `chessapp_client.py` — import PGN, `process`, poll analysis |
| Trainer coach chat | MCP chat | `chess_coach_chat.py` imports `chessapp_mcp.chat.run_chat_turn` |
| MCP | Trainer + Analyzer | HTTP clients in `mcp/chessapp_mcp/client.py` |
| MCP + coach | opening-theory | `sys.path` injection; `search_opening_theory` tool |
| Analyzer | ChessGrammar | HTTP POST for tactical themes on mistake positions |
| Analyzer | Local ML model | Optional `training/output/best_model.pt` in tactical verification merge |
| **chess_structure** | — | **Standalone** — not imported by trainer, analyzer, or MCP yet |

---

## 3. How the app runs locally

**Current (post-reorg):** two processes — `platform/./scripts/run-api.sh` (`:8000`) + `opening-trainer/npm run dev` (`:3000`). Both Next.js proxies target the platform API.

**Legacy:** separate `backend/` on `:8001` and `opening-trainer/backend/` — not required for normal development.

Environment examples are in root `README.md` (`DATABASE_URL`, `STOCKFISH_PATH`, `CHESSAPP_API_URL`, `OPENAI_API_KEY` for coach).

---

## 4. Opening Trainer (main product)

**Location:** `opening-trainer/`

### 4.1 Frontend (Next.js 16)

**App routes** (`opening-trainer/app/`):

| Route | Purpose |
|-------|---------|
| `/` | Home — course list, entry to study |
| `/course/[courseId]` | Course detail — chapters, lines, depth selector, Read/Practice modes |
| `/train/[lineId]` | Learn mode — step-through line with expected moves |
| `/review` | Spaced repetition review queue |
| `/dashboard` | Daily goal, streak, 7-day activity chart |
| `/account` | Study profile, platform linking, sync settings |
| `/games` | Cached Lichess/Chess.com games list |
| `/games/[id]` | Game detail + Stockfish analysis UI |
| `/gaps` | Paste PGN or `?game=id` — repertoire gap report |
| `/prep` | Personal prep lines list |
| `/prep/new`, `/prep/[lineId]`, `/prep/train/[lineId]` | Create, edit, train user prep lines |
| `/chat` | AI chess coach (OpenAI + MCP tools) |
| `/admin`, `/admin/courses/[courseId]` | Course/line editor (admin API key) |

**Key components:**

- `OpeningBoardTrainer.tsx` — core study board (moves, hints, arrows, promotion)
- `GameStockfishAnalysis.tsx` — game review with eval bar, move list, book panel
- `ChessCoachChat.tsx` — coach UI with board attachments
- `LichessBookPanel.tsx` — master-game stats per position (via analyzer API)
- `PrepBoardTrainer.tsx` — prep line training

**API proxies** (`next.config.ts`):

- `/opening-api/*` → trainer backend (default `http://127.0.0.1:8000`)
- `/analysis-api/*` → analyzer backend (default `http://127.0.0.1:8001`)

### 4.2 Backend (FastAPI)

**Entry:** `opening-trainer/backend/app/main.py`

**Routers:**

| Router | Prefix | Responsibility |
|--------|--------|----------------|
| `public` | `/api` | Courses, lines, opening state, try-move, progress, review, stats, gap analysis |
| `profile` | `/api/profile` | Register/login/me, dashboard, daily goal settings |
| `platforms` | `/api/profile` | Platform accounts, game sync, Stockfish jobs (single + batch) |
| `prep` | `/api/prep` | User prep lines CRUD, PGN import/export, opening state, progress |
| `chat` | `/api/chat` | Coach sessions and `POST /api/chat` turn |
| `intelligence` | `/api/profile/intelligence` | Weakness report, snapshot rebuild |
| `admin` | `/api/admin` | Course/line CRUD, PGN import, seed (API key required) |

**Core services:**

| Service | File | What it does |
|---------|------|--------------|
| Opening logic | `opening_logic.py`, `line_steps.py`, `line_detail.py` | Move trees, expected moves, branching steps |
| Gap analysis | `services/opening_gaps.py` | Compare PGN against repertoire → “left book” points |
| Platform sync | `services/platform_sync.py`, `external/lichess.py`, `external/chesscom.py` | Pull games from Lichess/Chess.com |
| Analyzer bridge | `services/chessapp_client.py` | HTTP to chessapp: import PGN, process game |
| Game analysis | `services/game_analysis.py`, `analysis_jobs.py` | Orchestrate import + Stockfish; batch parallelism |
| Coach | `services/chess_coach_chat.py` | Delegates to `chessapp_mcp.chat` |
| Intelligence | `services/intelligence_*.py` | Aggregate opening/mistake patterns per `client_id` |
| Daily activity | `services/daily_activity.py` | Dashboard streaks and logs |
| Prep | `prep_tree.py`, `prep_detail.py`, `services/prep_pgn.py` | Tree-shaped user lines |

**Startup:** On lifespan, `init_db()` + `seed_from_json_if_empty()` loads `data/courses.json` if the DB is empty (sample Italian, London, Caro-Kann courses).

### 4.3 Features implemented

#### Phase 1 — Core study

- **Courses & lines** — JSON-seeded repertoire; chapters, comments, arrows on steps, branching via `line_steps` JSON
- **Learn mode** — Step-through with expected moves, hints, promotion modal, keyboard shortcuts
- **Review mode** — Move-level spaced repetition (SM-2-style scheduling on `move_progress`)
- **Lichess book panel** — Master-game stats during study (analyzer `GET /api/opening`)

#### Phase 2 — Depth and practice

- **Chapters** and per-line **default learn depth** (`max_plies`)
- **Read** and **Practice** modes on course pages
- **PGN export** for courses and lines
- Course page **depth selector**

#### Phase 3 — Profile and dashboard

- **Study profiles** — Token-based `client_id` in `localStorage` (no full OAuth yet)
- **Dashboard** — Daily goal, streak, 7-day activity
- **Opening gap analysis** — `POST /api/opening/analyze-pgn`
- **Account** page for profile and platform settings

#### Platform games

- Link **Chess.com** or **Lichess** on Account
- **Sync** with filters: time class, date range, max games, incremental sync
- Games in `imported_games`; browse on Games
- **Single-game analysis** — import to analyzer, Stockfish, interactive board + eval bar
- **Batch analysis** — “Analyze up to 20” / “all shown”; 2 parallel by default; `analysis_complete` flag

#### Prep lines (user repertoire)

- CRUD for personal lines (`prep_lines`)
- Tree storage via `prep_tree.py` (branches, not only linear SAN lists)
- PGN import/export, train mode, move-level progress (`prep_move_progress`)

#### AI coach

- `POST /api/chat` with session history in Postgres (`coach_chat_sessions`, `coach_chat_messages`)
- OpenAI tool-calling loop over MCP tool implementations (same tools as Cursor MCP)
- Board context attachments on messages (`board_context_json`)
- Prefetches opening theory when relevant

#### Player intelligence

- `GET /api/profile/intelligence/report` — aggregated weaknesses (openings, motifs from snapshots)
- Snapshots stored on `imported_games.intelligence_snapshot` after analysis
- Rebuild endpoint for backfill

---

## 5. Chessapp Analyzer

**Location:** `backend/`

Dedicated **deterministic chess engine layer**: positions, evaluations, mistakes, openings, motifs. The LLM should not replace this logic.

### 5.1 API surface

| Router | Prefix | Endpoints (summary) |
|--------|--------|---------------------|
| `games` | `/api/games` | `POST /import`, `GET /`, `GET /{id}`, `POST /{id}/process`, `POST /{id}/analyze`, `POST /{id}/tag-mistakes` |
| `analyze` | `/api/analyze` | `POST /fen`, `POST /fen/multipv` — ad-hoc position analysis |
| `opening_book` | `/api/opening` | `GET ?position=` — Lichess explorer (cached in Postgres) |
| `themes` | `/api/themes` | `POST /predict` — ChessGrammar tactical motifs |
| `connected_accounts` | `/api/users/...`, `/api/external/...` | Lichess/Chess.com link and sync (analyzer’s own user model) |

**Lifespan:** Initializes **Stockfish pool** (`stockfish_pool.py`) on startup; shuts down pool and game-processing executor on exit.

### 5.2 Analysis pipeline

**Full game processing** (`services/game_insights/pipeline.py`):

1. **Stockfish** — Parallel UCI analysis per position (`stockfish_analysis.py`, configurable pool size and depth)
2. **Move quality** — Blunder / mistake / inaccuracy tags (`move_quality.py`)
3. **Tactical motifs** — ChessGrammar on pre-move FENs for flagged moves only (`game_theme_integration.py`, `position_themes.py`)
4. **Opening enrichment** — Lichess explorer per position (`opening/`)
5. **Insights assembly** — Phases, accuracy, opening variation name, motif highlights (`game_insights/` submodules)

**Supporting services:**

| Area | Modules | Notes |
|------|---------|-------|
| PGN ingestion | `pgn_ingestion.py` | PGN → `games`, `positions`, `game_positions` |
| Stockfish pool | `stockfish_pool.py`, `core/config.py` | `STOCKFISH_POOL_SIZE`, threads, parallelism caps |
| Opening cache | `opening/`, `models/opening_cache.py` | Reduces Lichess API calls |
| External sync | `external/lichess.py`, `external/chesscom.py` | Separate from trainer sync (analyzer Postgres users) |
| Tactical verification | `tactical_verification/` | Multipv + detectors; optional local PyTorch merge |
| Theme inference | `theme_inference.py` | Loads `training/output/best_model.pt` when present |

### 5.3 Legacy frontend

**Location:** `frontend/` (Next.js 14)

Routes: home, `games/`, `games/[id]`, `import/`, `accounts/`

Components: `GameAnalysisView.tsx`, `EvalBar.tsx`, `OpeningBookPanel.tsx`, `react-fen-chess-board`

This UI is the **original chessapp analyzer**; the active product UI is Opening Trainer, which proxies analyzer APIs for game review.

---

## 6. MCP agent layer

**Location:** `mcp/chessapp_mcp/`

**Purpose:** Thin orchestration — validate inputs, call internal HTTP APIs, return JSON. **No chess logic** in MCP.

**Entry:** `python -m chessapp_mcp` → `server.main()` (FastMCP)

### 6.1 Module map

| Module | Role |
|--------|------|
| `server.py` | ~50 `@mcp.tool()` definitions wrapping trainer/analyzer/theory |
| `client.py` | `TrainerClient`, `AnalyzerClient` (httpx) |
| `config.py` | `OPENING_TRAINER_API_URL`, `CHESSAPP_API_URL`, `DEFAULT_CLIENT_ID` |
| `workflows.py` | Multi-step flows (sync + fetch, summarize openings) |
| `opening_theory.py` | Adds repo `opening-theory` to path; calls `search()` |
| `move_verify.py`, `line_position.py` | Legality + theory membership |
| `chat.py` | OpenAI tool loop; registers all MCP tools for the model |
| `analysis_wait.py` | Poll analyzer until analysis complete |
| `board_attachments.py`, `opening_coach_brief.py` | Coach UI context helpers |

### 6.2 Tool categories

- **Trainer study** — courses, lines, opening state, try-move, progress, review, stats, gaps
- **Trainer prep** — prep line CRUD, PGN, state, progress
- **Trainer profile** — dashboard, settings, intelligence report
- **Trainer games** — platform link/sync, list games, analyze single/batch, fetch latest from platform API
- **Analyzer** — import, game detail, process, analyze, opening book, themes, connected accounts
- **Theory** — `search_opening_theory`, `parse_line_position`, `verify_opening_move`

Full tool table: `mcp/README.md`

### 6.3 Coach chat path

```
User → Opening Trainer /chat UI
     → POST /api/chat (trainer)
     → chess_coach_chat.coach_chat_turn()
     → chessapp_mcp.chat.run_chat_turn()
     → OpenAI + tool calls → Trainer/Analyzer HTTP + opening-theory search
```

---

## 7. Opening theory RAG

**Location:** `opening-theory/`

**Purpose:** Retrieve Wikibooks chess opening theory passages for coach answers and MCP `search_opening_theory`.

### 7.1 Pipeline (offline, `scripts/`)

1. Filter/extract pages from `enwikibooks-latest-pages-articles.xml` (~900MB at repo root)
2. Parse wikitext → structured records (`parser/pipeline.py`, `body.py`, `moves.py`, `eco.py`)
3. Build `index/variations.jsonl` (and `variations_from_xml.jsonl`)
4. Optional: `build_opening_theory_embeddings.py` → vector index
5. `generate_opening_theory_tree.py` → `theory_tree.jsonl`

### 7.2 Search (`search/`)

| Module | Role |
|--------|------|
| `retriever.py` | `search()` — hybrid keyword + embedding scoring |
| `embeddings.py` | OpenAI embeddings store |
| `position.py` | FEN from SAN move lists |
| `context_enrichment.py` | Parent context, transposition peers |

Default weights: keyword 0.35, vector 0.65. Index cached in memory per path.

**Consumers:** MCP `opening_theory.py`, coach chat prefetch, CLI `scripts/search_opening_theory.py`

---

## 8. Pawn structure library (`chess_structure`)

**Location:** `chess_structure/`

**Purpose:** Classify **pawn structures from FEN only** — no opening names, no move-order dependence. Aligned with simplifychess-style taxonomy in `catalog.py`.

### 8.1 Public API

```python
from chess_structure import (
    analyze_position,           # features + classified structures
    extract_position_features,  # raw pawn geometry features
    classify_structures,        # list of {id, confidence, ...}
    catalog_summary,
    structures_by_family,
)
```

### 8.2 Module layers

| Layer | File | Responsibility |
|-------|------|----------------|
| Geometry | `pawn.py` | Pawn squares, files, ranks |
| Features | `features.py` | Islands, chains, open/semi-open files, passed/backward pawns, majorities |
| Classifiers | `classifiers.py` | Named detectors: isolani, carlsbad, hedgehog, dragon, stonewall, etc. |
| Catalog | `catalog.py` | `StructureSpec`, `OFFICIAL_STRUCTURE_IDS`, families |

### 8.3 Reference data

- `structures/*.txt` — Long-form teaching prose (catalog-linked; sole RAG source)
- `index/structure_chunks.jsonl` — Chunk index (`scripts/build_structure_index.py`)
- `index/structure_embeddings.jsonl` — Optional hybrid search (`scripts/build_structure_embeddings.py`)
- `tests/positions.txt` — Data-driven test FENs with expected structures/features

### 8.4 Integration

- **Classifier + RAG:** `coach_payload.build_pawn_structure_payload` classifies FEN, retrieves excerpts via `chess_structure/search/retriever.py` (keyword; hybrid when embeddings exist).
- **HTTP:** `GET /api/structure/analyze?position=<fen>&query=...` on chessapp backend (`:8001`).
- **MCP:** `analyze_pawn_structure`, `search_structure_theory`; coach chat pre-computes `pawn_structure` when a move list yields a FEN and classifier hits.

---

## 9. ML training track

**Locations:** `training/`, `colab_training/`

**Purpose:** Train a **multi-label tactical motif classifier** from Lichess puzzle data (separate from production ChessGrammar motifs).

| Script | Role |
|--------|------|
| `train.py` | Main training loop |
| `precompute_tensors.py` | Shard precomputed board tensors |
| `dataset.py`, `encode_board.py`, `labels.py`, `model.py` | Data pipeline + CNN-style model |
| `evaluate.py`, `tune_thresholds.py` | Evaluation and threshold tuning |

**Artifacts:** `training/output/best_model.pt` — optionally loaded by `backend/app/services/theme_inference.py` for tactical verification merge.

**colab_training/** — Same scripts + `run_colab.ipynb` for Google Colab.

---

## 10. Shared UI and frontends

### 10.1 Shared chess board

**Location:** `shared/chess-board/`

NPM package `@chessapp/board` — React wrapper around `react-chessboard` + `chess.js`.

Consumed via `file:../shared/chess-board` in `opening-trainer/package.json` and `frontend/package.json`.

Note: a copy may also exist under `opening-trainer/lib/chess-board`; **`shared/chess-board` is canonical**.

### 10.2 Two frontends

| Frontend | Stack | Status |
|----------|-------|--------|
| `opening-trainer/` | Next.js 16 | **Active product UI** |
| `frontend/` | Next.js 14 | Legacy analyzer-only UI |

---

## 11. Data stores and models

### 11.1 Two databases

| Database | Used by | Typical URL |
|----------|---------|-------------|
| `opening_trainer` | Trainer API | `postgresql://.../opening_trainer` |
| `chess_app` | Analyzer API | `postgresql://.../chess_app` |

Trainer can fall back to SQLite (`data/trainer.db`) if `DATABASE_URL` is unset.

**Identity gap:** Trainer uses anonymous `client_id` (localStorage); analyzer uses numeric `user_id` (default `1` via `CHESSAPP_USER_ID`).

### 11.2 Trainer tables (highlights)

| Table | Purpose |
|-------|---------|
| `courses`, `lines` | Repertoire content |
| `move_progress`, `line_progress` | SRS per move / per line |
| `study_profiles`, `study_settings`, `study_daily_logs` | Profile, daily goal, activity |
| `platform_accounts`, `imported_games` | Synced games |
| `imported_games.analysis_game_id` | Link to analyzer `games.id` |
| `imported_games.analysis_complete` | Stockfish finished all plies |
| `imported_games.intelligence_snapshot` | JSON weakness snapshot |
| `prep_lines`, `prep_line_progress`, `prep_move_progress` | User prep repertoire |
| `coach_chat_sessions`, `coach_chat_messages` | Coach history + board context |

### 11.3 Analyzer tables (highlights)

| Table | Purpose |
|-------|---------|
| `users`, `games` | Ownership and game metadata |
| `positions`, `game_positions` | Per-ply FENs |
| `engine_analyses` | Stockfish evals per position |
| `mistake_tags` | Blunder/mistake/inaccuracy |
| `opening_cache` | Cached Lichess explorer responses |
| `game_position_themes` | ChessGrammar motif labels |
| `connected_accounts` | Platform links for analyzer sync |

Migrations: `opening-trainer/backend/alembic/`, `backend/alembic/`

---

## 12. End-to-end flows

### Study a repertoire line

1. User opens `/course/[id]` → `GET /api/courses/{id}`
2. Starts `/train/[lineId]` → `POST /api/opening/state`, `POST /api/moves/try`
3. Progress saved → `POST /api/progress`
4. Optional: Lichess book → `GET /analysis-api/api/opening?position=...`

### Sync and analyze a platform game

1. Account → link platform → `POST /api/profile/platforms`
2. Sync → `POST /api/profile/platforms/{id}/sync` → `imported_games`
3. Analyze → `POST /api/profile/games/{id}/analyze`
4. Trainer → `chessapp_client.import_pgn` → analyzer `POST /api/games/import`
5. Trainer → `process_game` → analyzer pipeline (Stockfish + tags + motifs)
6. UI polls `GET /api/profile/games/{id}/analysis` and renders `GameStockfishAnalysis`

### Repertoire gap check

1. User pastes PGN on `/gaps` or passes `?game=id`
2. `POST /api/opening/analyze-pgn` → `opening_gaps.py` walks PGN vs stored lines
3. Returns first deviation from repertoire with line/course references

### Coach question about recent games

1. `POST /api/chat` with message history
2. `run_chat_turn` may call `trainer_fetch_latest_game`, `trainer_summarize_recent_openings`, `search_opening_theory`, `analyzer_get_game`, etc.
3. Response + optional board attachments stored in `coach_chat_messages`

---

## 13. Testing

| Suite | Path | Coverage |
|-------|------|----------|
| **chess_structure** | `chess_structure/tests/` | Features, classifiers, data-driven `positions.txt` |
| **opening-theory** | `opening-theory/tests/` | SAN parsing, FEN from moves, retriever routing, context enrichment |
| **mcp** | `mcp/tests/test_move_verify.py` | Move legality, theory membership, `fen_key` |

**Not covered in-repo:** Integration tests for FastAPI backends or frontend E2E.

Run structure tests:

```bash
PYTHONPATH=. pytest chess_structure/tests/ -v
```

---

## 14. Configuration reference

### Trainer (`opening-trainer/backend/.env`)

| Variable | Purpose |
|----------|---------|
| `DATABASE_URL` | Postgres (or SQLite fallback) |
| `CHESSAPP_API_URL` | Analyzer base URL (`http://127.0.0.1:8001`) |
| `CHESSAPP_USER_ID` | Analyzer user for PGN import |
| `ANALYSIS_MAX_PARALLEL` | Batch Stockfish parallelism (default 2) |
| `OPENAI_API_KEY` | Coach chat |
| CORS origins | Via `config.py` |

### Analyzer (`backend/.env`)

| Variable | Purpose |
|----------|---------|
| `DATABASE_URL` | Postgres |
| `STOCKFISH_PATH` | UCI binary (required for analysis) |
| `STOCKFISH_POOL_SIZE`, `STOCKFISH_THREADS` | Engine pool |
| `ANALYSIS_DEPTH` | Default search depth |
| `LICHESS_TOKEN` | Optional, for opening explorer API |
| ChessGrammar URL/key | Tactical motif API |

### MCP (`mcp` env or Cursor `mcp.json`)

| Variable | Purpose |
|----------|---------|
| `OPENING_TRAINER_API_URL` | Default `http://127.0.0.1:8000` |
| `CHESSAPP_API_URL` | Default `http://127.0.0.1:8001` |
| `DEFAULT_CLIENT_ID` | Trainer study client id |
| `CHESSAPP_USER_ID` | Analyzer user id |

---

## 15. Known limitations and roadmap

### Current limitations

- **No unified login** — Trainer `client_id` vs analyzer `user_id`
- **Batch jobs in-process** — Restarting trainer API cancels running batch analysis
- **Stockfish is CPU-heavy** — Long games take minutes; batch defaults to 2 parallel
- **Two frontends** — Only `opening-trainer` is actively developed for product UX
- **chess_structure not in product path** — Library ready, not exposed in APIs or UI
- **Large repo artifacts** — Wikibooks XML, training parquet (clone size)

### Suggested next steps (from README / Execution_doc)

- Game-driven study loop: Games → Gaps → Train in one click
- Mistake-driven training from analysis blunders
- Creator platform (tree editor, public courses)
- Unify identity across trainer and analyzer Postgres
- Structure-aware coaching using `chess_structure`
- Deeper intelligence dashboards and chat workflows

---

## Related documentation

| Document | Content |
|----------|---------|
| [README.md](../README.md) | Quick start, ports, API table |
| [Execution_doc.md](../Execution_doc.md) | Product strategy and long-term vision |
| [chess_structure/README.md](../chess_structure/README.md) | Structure taxonomy and detection rules |
| [mcp/README.md](../mcp/README.md) | MCP setup and full tool list |
| [opening-trainer/AGENTS.md](../opening-trainer/AGENTS.md) | Next.js 16 agent notes |

---

*Generated as a monorepo-wide module and architecture reference. Update this file when adding new routers, MCP tools, or product surfaces.*
