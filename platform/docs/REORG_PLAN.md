# Chessapp Reorganization Plan

**Status:** Draft — **audited against full codebase (May 2026)**; see [§13 Post-audit revisions](#13-post-audit-revisions-full-app-review).  
**Vision:** Coach-first product powered by MCP tools. **Games** (synced + analyzed library), **Prep** (trees), **Analysis** and **Insights** at game and position scope.

**Explicitly out of scope for this reorg:** changing or removing **courses** (catalog, learn, review, SRS, admin) or **gaps** (`POST /api/opening/analyze-pgn` vs course lines, `/gaps` UI). Leave them as-is; migrate surrounding modules without touching that behavior.

**Companion docs:** [APP_DOCUMENTATION.md](./APP_DOCUMENTATION.md) (current state), root [README.md](../README.md) (runbook until updated).

---

## 1. Principles

1. **Coach is the jewel** — default landing; all capabilities reachable via chat + MCP tools.
2. **Deterministic chess lives in Analysis** — Stockfish, move tags, motifs, opening labels, pawn structures. No LLM in this layer.
3. **Insights explain and aggregate** — game snapshots, player patterns, position briefs, Wikibooks RAG. No Stockfish here.
4. **Games owns synced history** — Lichess/Chess.com cache is the source of truth for “my games.”
5. **Prep owns trees** — user repertoire; coach gets read first, write later.
6. **Agent (MCP) is thin** — HTTP calls only; shared by Cursor and in-app coach.
7. **One user, one API, one database** (target) — eliminate `client_id` vs `CHESSAPP_USER_ID=1` split and dual Postgres DBs for product flows.
8. **Strangler migration** — old paths keep working until cutover; no big-bang rewrite.
9. **Server-side analysis only (target)** — browser must not call a second API for Stockfish, structures, or opening book; coach and games UIs go through `/api/analysis/*` and `/api/insights/*` (today `opening-trainer` hits `:8001` directly via `/analysis-api`).
10. **Courses and gaps unchanged** — no prep-based gaps, no course table removal, no nav cuts for `/`, `/course`, `/train`, `/review`, `/gaps`, `/admin` during this reorg.

---

## 2. Target architecture

```mermaid
flowchart TB
  subgraph ui [apps/web]
    CoachUI[/coach — default/]
    GamesUI[/games]
    PrepUI[/prep]
  end

  subgraph api [services/api :8000]
    CoachR[/api/coach]
    GamesR[/api/games]
    PrepR[/api/prep]
    AnalysisR[/api/analysis]
    InsightsR[/api/insights]
  end

  subgraph packages [packages/]
    CoachP[coach]
    GamesP[games]
    PrepP[prep]
    AnalysisP[analysis]
    InsightsP[insights]
    AgentP[agent MCP]
    SharedP[shared]
  end

  CoachUI --> CoachR
  GamesUI --> GamesR
  PrepUI --> PrepR

  CoachR --> CoachP
  CoachP --> AgentP
  AgentP --> GamesR
  AgentP --> AnalysisR
  AgentP --> InsightsR
  AgentP --> PrepR

  GamesR --> GamesP
  GamesP --> AnalysisR
  AnalysisR --> AnalysisP
  InsightsR --> InsightsP
  InsightsP --> AnalysisP

  AnalysisP --> SF[Stockfish]
  AnalysisP --> LIC[Lichess explorer]
  AnalysisP --> CG[ChessGrammar]
  InsightsP --> RAG[Wikibooks index]
```

### End-state repo layout

```
chessapp/
  packages/
    shared/           # schemas, fen utils, line_tree, config
    games/            # platform sync, imported_games, game APIs
    analysis/         # engine + enrichment (game + position)
    insights/         # snapshots + aggregates + knowledge/
    prep/             # prep_lines, progress, PGN, gaps vs prep
    coach/            # sessions, chat turn, board context
    agent/            # MCP server + tool registry
  apps/
    web/              # Next.js — coach, games, prep
  services/
    api/              # FastAPI compositor (single deployable)
  scripts/            # Wikibooks build, one-off migrations
  training/           # offline ML (not imported at API startup)
  docs/
  legacy/             # optional: frozen backend/, opening-trainer/ during migration
```

### What we remove or freeze

| Current | Action |
|---------|--------|
| `opening-trainer/` courses, learn, review, SRS, `/gaps`, `/admin` | **Keep as-is** for this reorg (optional later `packages/repertoire/` move only) |
| `frontend/` legacy analyzer UI | **Archive** after games detail parity |
| `backend/` as separate deployable | **Merge into** `packages/analysis` + shared DB |
| `CHESSAPP_API_URL` cross-service hop | **Remove** when analysis is in-process or same API |
| `opening_service/api-1.json` | Move to `docs/reference/` |
| Duplicate `chess-board` under `opening-trainer/lib/` | Use `packages/shared/board` only |

---

## 3. Module specifications

### 3.1 `packages/games`

**Responsibility:** Platform integration and cached game library.

**Owns tables:**
- `platform_accounts` (provider, username, last_synced_at)
- `imported_games` (source, source_game_id, raw_pgn, metadata, `user_id`)
- `imported_games.analysis_run_id` (FK → analysis, replaces `analysis_game_id`)
- `imported_games.analysis_status` (`none` | `pending` | `complete` | `failed`)
- `imported_games.insights_snapshot_id` (optional FK or JSON pointer)

**API (`/api/games`):**

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/accounts` | List linked Lichess/Chess.com accounts |
| POST | `/accounts` | Link account |
| DELETE | `/accounts/{id}` | Unlink |
| POST | `/accounts/{id}/sync` | Pull games (filters: time class, dates, max, incremental) |
| GET | `/` | List cached games (filters, pagination) |
| GET | `/{id}` | Game metadata + PGN + pointers to analysis/insights |
| POST | `/{id}/analyze` | Queue full-game analysis (delegates to analysis) |
| POST | `/analyze-batch` | Batch queue |
| GET | `/analyze-batch/status` | Batch progress |

**Source migration:**
- `opening-trainer/backend/app/routers/platforms.py`
- `opening-trainer/backend/app/services/platform_sync.py`
- `opening-trainer/backend/app/services/external/lichess.py`, `chesscom.py`
- Drop duplicate `backend/.../connected_accounts` for trainer flows (analyzer-only sync can merge later)

**Does not:** Run Stockfish, run OpenAI, store prep trees.

---

### 3.2 `packages/analysis`

**Responsibility:** Deterministic analysis for **whole games** and **single positions**.

#### Game scope

Pipeline (existing `game_insights/pipeline.py` logic):

1. Ingest PGN → `analysis_runs`, `game_positions`, `positions`
2. Stockfish per ply (pooled UCI)
3. Move quality tags (blunder / mistake / inaccuracy)
4. ChessGrammar motifs on flagged plies
5. Enrichment per ply: Lichess opening name, **pawn structures** (`chess_structure`)
6. Phases, accuracy, opening variation summary

**API (`/api/analysis/games`):**

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/import` | PGN → run (internal; games may call) |
| POST | `/runs/{run_id}/process` | Execute pipeline |
| GET | `/runs/{run_id}` | Status + summary |
| GET | `/runs/{run_id}/positions` | Per-ply evals, tags, motifs, structures |
| POST | `/fen` | Ad-hoc FEN (existing analyze API) |
| POST | `/fen/multipv` | Multi-PV (existing) |

#### Position scope

For coach board questions and “what is this position?”

**API (`/api/analysis/positions`):**

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/` | Body: `{ fen, depth?, multipv? }` → eval, best moves, opening label, `structure_ids[]`, optional motif probe |
| GET | `/{fen_key}` | Cached position analysis if exists |
| GET | `/structure` | **Already exists** as `GET /api/structure/analyze` — merge here (structures + optional structure-theory excerpts); used by games UI, legacy frontend, coach prefetch |

**Persist:** `position_analyses` (fen_key, fen, eval, pv, opening_name, structure_ids, computed_at).

**Pipeline split (critical):** Today `game_insights/pipeline.py` runs Stockfish **and** builds `GameInsightsPayload` into `games.insights_json` in one pass. When extracting `packages/analysis`, move **steps 1–5** (engine, tags, motifs, per-ply opening + structures) to analysis tables; move **payload assembly + player rollups** to `insights` triggered on `analysis_run` complete. Trainer’s duplicate `imported_games.intelligence_snapshot` merges into `insights` snapshots keyed by `imported_game_id`.

**Source migration:**
- Entire `backend/app/` → split as above
- `chess_structure/` → `analysis/enrichment/structures/` (replace `sys.path` hack in `pawn_structure_service.py`)
- `opening-trainer/.../game_analysis.py`, `chessapp_client.py` → delete after games calls analysis in-process
- Retire unused paths: `theme_inference.py`, `tactical_verification/` (no HTTP routes; drop `torch` from API deps unless re-enabled)
- `position_imports` table — unused; do not migrate

**Does not:** Wikibooks prose (except structure corpus excerpts if kept on analysis route), chat, prep trees.

---

### 3.3 `packages/insights`

**Responsibility:** Derived intelligence for **games** and **positions**; external knowledge retrieval.

#### Game scope

- Build/update snapshot when analysis completes
- Fields: opening family, mistake counts, motif histogram, accuracy, phase weaknesses, prep deviation (if prep lines exist)
- Player-level rollups: “last 20 games”, opening win rates, recurring motifs

**API (`/api/insights/games`):**

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/snapshots/{imported_game_id}` | Game insight snapshot |
| POST | `/snapshots/{imported_game_id}/rebuild` | Recompute from analysis run |
| GET | `/players/me/report` | Aggregated weakness report (replaces intelligence router) |
| POST | `/players/me/rebuild` | Rebuild all snapshots |

#### Position scope

Coach-oriented brief (no engine re-run):

- Structure names + one-line plan (from analysis tags + templates)
- Opening name / ECO if available
- Top Wikibooks `search()` hits for query or FEN context

**API (`/api/insights/positions`):**

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/brief` | Body: `{ fen, query?, include_theory? }` → structured brief + optional RAG passages |

**Knowledge subpackage:** `insights/knowledge/`
- Move `opening-theory/search/` here
- Index built by `scripts/build_opening_theory_*.py` → `insights/knowledge/index/`

**Source migration:**
- `opening-trainer/.../intelligence_*.py`, `routers/intelligence.py`
- `imported_games.intelligence_snapshot` → normalized `game_insight_snapshots` table
- `opening-theory/` → `insights/knowledge/`

**Does not:** Stockfish, PGN sync.

---

### 3.4 `packages/prep`

**Responsibility:** User-owned prep trees and training progress.

**Owns tables:**
- `prep_lines` (tree JSON, name, side, tags)
- `prep_line_progress`, `prep_move_progress`

**API (`/api/prep`):**

| Method | Path | Purpose |
|--------|------|---------|
| GET/POST | `/lines` | CRUD |
| GET/PATCH/DELETE | `/lines/{id}` | |
| POST | `/pgn/import` | |
| GET | `/lines/{id}/export.pgn` | |
| POST | `/lines/{id}/state` | Opening-state for trainer board |
| GET | `/lines/{id}/variations` | Branch list for prep editor/train (**exists today**, was missing from plan) |
| POST | `/progress` | Training progress |
| GET | `/review/due` | **Decide later:** prep move SRS (`PrepMoveProgress.next_review_at` exists but no API/UI today) |
| — | — | **No `POST /api/prep/gaps` in this reorg** — course gaps stay at `POST /api/opening/analyze-pgn` (`opening_gaps.py`) |

**Coach / MCP prep access:**
- **Read + write already exist in MCP:** `prep_create_line`, `prep_update_line`, `prep_import_pgn`, etc. Plan “write later” is wrong — focus on **guardrails** (confirm destructive writes) and **HTTP parity**, not greenfield write APIs.

**Source migration:**
- `opening-trainer/backend/app/routers/prep.py`
- `prep_tree.py`, `prep_detail.py`, `services/prep_*.py`

**Does not:** Platform sync, Stockfish.

---

### 3.5 `packages/coach`

**Responsibility:** In-app chess coach UX backend.

**Owns tables:**
- `coach_sessions`, `coach_messages` (content, `boards_json`, `board_context_json`, `tool_calls_json`)

**API (`/api/coach`):**

| Method | Path | Purpose |
|--------|------|---------|
| GET/DELETE | `/sessions` | List / delete sessions |
| GET | `/sessions/{id}` | History |
| POST | `/chat` | Body: messages + optional `game_id`, `fen`, `prep_line_id` → assistant reply |

**Implementation:**
- `run_chat_turn()` calls **`packages/agent`** tool implementations (not raw HTTP from trainer)
- Prefetch: if message mentions game → tools fetch analysis/insights; if FEN on board → `insights_positions_brief` + `analysis_positions`

**Source migration:**
- `opening-trainer/backend/app/routers/chat.py`
- `services/chess_coach_chat.py` (remove `sys.path` hack)
- `services/coach_chat_store.py`, `coach_board_context.py`

---

### 3.6 `packages/agent` (MCP)

**Responsibility:** MCP server exposing tools that call `services/api` (or internal service layer during monolith phase).

**Entry:** `python -m agent` (rename from `chessapp_mcp`).

**Tool catalog (target names):**

| Group | Tools |
|-------|--------|
| **games** | `games_list_accounts`, `games_link_account`, `games_sync`, `games_list`, `games_get`, `games_fetch_latest` |
| **analysis** | `analysis_run_game`, `analysis_wait_game`, `analysis_get_game`, `analysis_analyze_position` |
| **insights** | `insights_game_snapshot`, `insights_player_report`, `insights_position_brief`, `insights_search_theory` |
| **prep** | `prep_list_lines`, `prep_get_line`, `prep_save_line`, … (existing prep tools; keep `trainer_analyze_pgn_gaps` for course gaps) |
| **workflows** | `workflow_sync_analyze_summarize` (optional composite) |

**Rules:**
- No `python-chess` logic beyond move legality helpers in `shared`
- All tools return JSON serializable for the model
- `DEFAULT_USER_ID` / session auth replaces `DEFAULT_CLIENT_ID` over time

**Source migration:**
- `mcp/chessapp_mcp/*` → `packages/agent/`

---

### 3.7 `packages/shared`

- `line_tree` — unify `line_steps` + `prep_tree`
- Pydantic schemas shared across packages
- `fen_key` normalization
- `packages/shared/board` — React board (from `shared/chess-board`)
- DB `Base`, session factory (single database)

---

## 4. Identity and database

### 4.1 User model

**Target:** `users` table with `id` (UUID or bigint).

| Today | Target |
|-------|--------|
| `study_profiles` + `client_id` in localStorage | `users` + session token or JWT |
| `CHESSAPP_USER_ID=1` | `user_id` on all rows |
| Two Postgres DBs | **One** `DATABASE_URL` for product |

**Migration step:** Add `user_id` to `imported_games`, `prep_lines`, `coach_sessions`. Backfill: one user per distinct `client_id`. Map existing analyzer `games.user_id` to same user when merging analysis tables.

### 4.2 Core ER (simplified)

```
users
  ├── platform_accounts
  ├── imported_games ──► analysis_runs
  │                         └── game_positions ──► positions
  ├── game_insight_snapshots (imported_game_id)
  ├── prep_lines
  └── coach_sessions ──► coach_messages

position_analyses (fen_key, user_id optional for cache)
```

**Key change:** `imported_games.analysis_game_id` → `imported_games.analysis_run_id` pointing at `analysis_runs` in the **same** database (no cross-DB integer).

---

## 5. Web app (`apps/web`)

### 5.1 Routes

| Route | Module | Notes |
|-------|--------|-------|
| `/coach` | Coach | Primary focus (today `/chat`; rename route when convenient; **do not require** removing `/` as home) |
| `/`, `/course`, `/train`, `/review`, `/gaps`, `/admin` | **Courses + gaps** | **Unchanged** — keep routes, nav, and APIs |
| `/games` | Games | List, filters, batch analyze |
| `/games/[id]` | Games | Board, eval bar, motifs, insights panel |
| `/prep` | Prep | List lines |
| `/prep/[id]`, `/prep/new`, `/prep/train/[id]` | Prep | Edit + train |
| `/account`, `/dashboard` | Profile + stats | Keep; intelligence queue may still link to `/gaps?game=` |

### 5.2 API client

Single base URL: `/api` (Next.js rewrite to `services/api`).

Deprecate `/opening-api` + `/analysis-api` split.

### 5.3 Coach context wiring

- From **Games detail:** “Ask coach about this game” → `/coach?gameId=`
- From **board:** pass FEN in `board_context` on each chat turn
- From **Prep:** “Ask coach about this line” → `prepLineId=`

---

## 6. Implementation phases

### Phase 0 — Scaffolding (2–3 days)

**Tasks:**
- [ ] Create `packages/`, `apps/web`, `services/api` directories
- [ ] Root `pyproject.toml` or uv workspace with editable packages
- [ ] `services/api/main.py` — health + stub routers
- [ ] Root `.env.example` (merged env vars)
- [ ] Add `docs/REORG_PLAN.md` to README links
- [ ] Tag git: `pre-reorg-baseline`

**Acceptance:** `uvicorn services.api.main:app` starts; packages importable.

---

### Phase 1 — Unified database + games package (5–7 days)

**Tasks:**
- [ ] Single Alembic history under `services/api/alembic/` (or `packages/shared/db/`)
- [ ] Add `users`, `user_id` columns; backfill from `client_id`
- [ ] Implement `packages/games` — move sync + `imported_games` APIs
- [ ] Trainer `platforms` router delegates to games or reverse proxy
- [ ] Web games pages call `/api/games/*` only

**Acceptance:**
- Link Lichess/Chess.com, sync, list games works with `user_id`
- No new dependency on `CHESSAPP_USER_ID` for sync

---

### Phase 2 — Analysis package + game pipeline (7–10 days)

**Tasks:**
- [ ] Move `backend/app` → `packages/analysis`
- [ ] Introduce `analysis_runs` linked from `imported_games`
- [ ] Mount `/api/analysis/games/*` and `/api/analysis/positions/*`
- [ ] Integrate `chess_structure` in enrichment step
- [ ] `games` POST analyze → calls analysis in-process (no HTTP to :8001)
- [ ] Data migration: existing analyzer `games.id` → `analysis_runs` where possible

**Acceptance:**
- Full game analyze from Games UI
- Game detail shows evals, mistakes, motifs, structures per ply
- `POST /api/analysis/positions` returns eval + structures for a FEN

---

### Phase 3 — Insights package (5–7 days)

**Tasks:**
- [ ] `game_insight_snapshots` + rebuild on analysis complete (absorb trainer `intelligence_snapshot` JSON + backend `games.insights_json` shape)
- [ ] Move intelligence report to `/api/insights/players/me/report` (replaces `/api/profile/intelligence/*`)
- [ ] Move `opening-theory` → `insights/knowledge/`; wire MCP `search_opening_theory` + coach prefetch
- [ ] Implement `POST /api/insights/positions/brief` (narrative layer on top of analysis position tags)
- [ ] **UI (optional):** port `StudyQueuePanel` to coach/games — not required to change `/gaps` links
- [ ] Hook snapshot rebuild on analysis completion (not inside Stockfish pipeline)

**Acceptance:**
- After analysis, game detail shows insights panel
- Coach tool `insights_position_brief` returns useful text for a FEN
- `insights_search_theory` works (MCP + coach)
- Existing `/gaps` + course-based gap analysis still works

---

### Phase 4 — Prep package (3–5 days)

**Tasks:**
- [ ] Move prep router/models to `packages/prep`
- [ ] Consolidate `line_steps` + `prep_tree` → `shared/line_tree` (prep side only; course `line_steps` can stay duplicated for now)
- [ ] (Optional) `GET /api/prep/review/due` if adding prep SRS later

**Out of scope:** prep-based gaps, `/gaps` UI changes, course gap API changes.

**Acceptance:**
- Prep CRUD + train + export + variations unchanged
- Course gaps (`/api/opening/analyze-pgn`, `/gaps`) untouched

---

### Phase 5 — Agent + coach (4–6 days)

**Tasks:**
- [ ] Move `mcp/chessapp_mcp` → `packages/agent`
- [ ] Rename tools to `games_*`, `analysis_*`, `insights_*`, `prep_*`
- [ ] Implement `packages/coach` — no sys.path; call agent tool registry in-process
- [ ] Update Cursor `mcp.json` example
- [ ] Coach UI as default route; context params (gameId, fen, prepLineId)

**Acceptance:**
- In-app `/coach` and Cursor MCP use same tools against new API
- Coach can: sync, list game, run analysis, read insights, read prep line

---

### Phase 6 — Web consolidation + legacy cutover (3–5 days)

**Tasks:**
- [ ] Move `opening-trainer/` → `apps/web` (or symlink during transition)
- [ ] Single Next.js proxy `/api` (remove `/opening-api` + `/analysis-api`; keep **5 min `proxyTimeout`** for coach)
- [ ] Point `analysis-api.ts`, `analyze-fen.ts`, `use-live-stockfish.ts` at `/api/analysis/*` only
- [ ] **Merge chess boards:** promote `opening-trainer/lib/chess-board` features (PromotionPicker, analysis overlays, themes) into `shared/chess-board`; delete fork; fix imports (today `package.json` points at shared but code uses `lib/`)
- [ ] **Do not** remove course/review/gaps/admin routes or change default `/` landing (unless product asks separately)
- [ ] Archive `frontend/` after parity check (accounts sync is duplicate of trainer Account)
- [ ] Shut down separate `:8001` deploy; document single-process dev

**Acceptance:**
- Dev: web + one API only; no browser calls to second port
- README updated

---

### Phase 7 — Courses / gaps (deferred)

**Not part of this reorg.** When revisited later: optional prep gaps, course deprecation, nav simplification. No tasks scheduled now.

---

### Phase 8 — Hardening (ongoing)

- [ ] Contract tests: each MCP tool vs API
- [ ] `packages/analysis/tests`, `insights/tests`, `games/tests`
- [ ] CI: pytest + ruff
- [ ] Wikibooks XML out of git (download script)
- [ ] Prep write tools for coach with guardrails

---

## 7. MCP ↔ API mapping (reference)

| MCP tool | HTTP |
|----------|------|
| `games_sync` | `POST /api/games/accounts/{id}/sync` |
| `games_list` | `GET /api/games` |
| `games_get` | `GET /api/games/{id}` |
| `analysis_run_game` | `POST /api/games/{id}/analyze` |
| `analysis_get_game` | `GET /api/analysis/games/runs/{run_id}` |
| `analysis_analyze_position` | `POST /api/analysis/positions` |
| `insights_game_snapshot` | `GET /api/insights/games/snapshots/{imported_game_id}` |
| `insights_player_report` | `GET /api/insights/players/me/report` |
| `insights_position_brief` | `POST /api/insights/positions/brief` |
| `insights_search_theory` | internal `knowledge.search()` |
| `prep_list_lines` | `GET /api/prep/lines` |
| `prep_get_line` | `GET /api/prep/lines/{id}` |

---

## 8. Environment variables (unified)

```env
# Core
DATABASE_URL=postgresql://...
API_PORT=8000
CORS_ORIGINS=http://localhost:3000

# Engine
STOCKFISH_PATH=/opt/homebrew/bin/stockfish
STOCKFISH_POOL_SIZE=8
ANALYSIS_DEPTH=20
ANALYSIS_MAX_PARALLEL=2

# External
LICHESS_TOKEN=
CHESSCOM_API_BASE_URL=https://api.chess.com
LICHESS_API_BASE_URL=https://lichess.org

# Coach
OPENAI_API_KEY=
CHAT_MODEL=gpt-4o-mini

# Motifs
CHESSGRAMMAR_URL=
CHESSGRAMMAR_API_KEY=

# Auth (phase 1+)
SESSION_SECRET=
```

Remove from target config: `CHESSAPP_API_URL`, `CHESSAPP_USER_ID`, trainer-only SQLite default for production.

---

## 9. Risks and mitigations

| Risk | Mitigation |
|------|------------|
| Long-running batch jobs lost on API restart | Persist job queue in DB or Redis (phase 8); keep in-process for dev |
| Analysis data migration breaks existing games | Keep `analysis_game_id` column read-only during transition; backfill script |
| Coach tool sprawl | Strict naming; one workflow tool per common user story |
| Large Wikibooks index in repo | Build step + artifact storage |
| Scope creep reviving courses | Explicit phase 7 deletion; prep-only gaps |

---

## 10. Definition of done (whole reorg)

- [ ] One API, one DB, one `user_id` model
- [ ] Core UI: Coach, Games, Prep (courses/gaps/dashboard may remain alongside)
- [ ] Game and position analysis + insights APIs documented and MCP-exposed
- [ ] Coach can sync games, analyze, explain game/position, read prep (write optional)
- [ ] No dependency on separate analyzer service for product flows
- [ ] Course study + course-based gaps still work (unchanged behavior)
- [ ] `docs/APP_DOCUMENTATION.md` updated to match new layout

---

## 11. First sprint (start here)

**Sprint goal:** Phase 0 + Phase 1 foundation — scaffolding + `games` package + `user_id`.

**Deliverables:**
1. `packages/games` with sync + list + get
2. `services/api` mounts `/api/games`
3. Migration: `users` + `user_id` on `imported_games`
4. `apps/web` games pages call new API (can still live under `opening-trainer/` until phase 6)
5. Smoketest doc in PR description

**Out of scope for sprint 1:** Merging analyzer DB, coach tool rename, course deletion.

---

## 12. Decision log

| Decision | Rationale |
|----------|-----------|
| Analysis and insights separate | Engine facts vs explanations; coach calls both |
| Structures inside analysis | Deterministic per-FEN; insights only narrates |
| Wikibooks inside insights | Query-time RAG, not per-ply engine work |
| Games owns sync | Matches user mental model “my games library” |
| Courses + gaps unchanged in this reorg | User decision; avoid blocking coach/games/analysis work |
| Single API monolith first | Split services later only if needed |
| Courses may shrink later | Not coupled to package migration phases |
| Keep `/account` through identity migration | Token register/login + platform linking not replaced by coach |
| Dashboard intelligence UI moves, not dropped | `StudyQueuePanel` is core coach-adjacent UX |
| Prep MCP write already shipped | Phase 5 = rename + guardrails, not new write tools |
| Drop legacy ML/torch from API image | ChessGrammar is production motif path |

---

## 13. Post-audit revisions (full app review)

Full pass over `opening-trainer/`, `backend/`, `mcp/`, `frontend/`, `chess_structure/`, `opening-theory/`. **Verdict: direction is right; plan needs the amendments above.** No new top-level product modules required.

### 13.1 What the audit confirmed

- Coach + MCP + games + prep + analysis/insights matches how the code is already evolving.
- Trainer **already** owns the product path for sync, batch analyze, coach, prep, intelligence.
- Analyzer **already** has position APIs (`/api/analyze/fen`, `/api/structure/analyze`, `/api/opening`) and game pipeline — merge target is clear.
- **55 MCP tools** exist; reorg is mostly rename and collapse duplicate `analyzer_*` vs `trainer_*` game paths; **course/SRS/gap tools stay**.

### 13.2 Gaps that required plan changes (now incorporated above)

| Finding | Plan change |
|---------|-------------|
| `POST /api/opening/analyze-pgn` uses **courses** | **Leave unchanged** for this reorg |
| `intelligence_snapshot` on `imported_games` duplicates `games.insights_json` | Insights owns snapshots; dual-write during migration |
| `game_insights` pipeline mixes analysis + insights | Explicit split in Phase 2/3 |
| Browser calls `:8001` for FEN, structures, opening (`analysis-api.ts`) | Principle §9; Phase 6 client cleanup |
| `GET /api/structure/analyze` already on backend | Listed under `analysis/positions` |
| MCP prep write tools already exist | Removed “write later” from prep coach access |
| `lib/chess-board` is active fork, not `shared/` | Phase 6 merge board, not delete lib blindly |
| `/chat` not `/coach`; `/` is courses | Redirect + rename in Phase 6 |
| `/account`, `/dashboard`, daily goals | Keep account; migrate dashboard queue to coach/games |
| `PrepMoveProgress` SRS schema without review API | Decide add `/prep/review/due` or drop SRS for prep |
| `backend/connected_accounts` + trainer `platform_accounts` | Phase 1 merges into `games`; delete analyzer-only duplicate sync |
| Legacy `frontend/` + `user_id` accounts | Explicit archive checklist in Phase 6 |
| `theme_inference` / `torch` unused by routes | Do not port to analysis package |
| `structure_theory` MCP + coach prefetch | Keep: analysis = detection; insights = structure RAG search |

### 13.3 MCP tool migration map (summary)

**Keep (course/SRS/gaps — no deprecation in this reorg):** `trainer_list_courses`, `trainer_get_course`, `trainer_get_line`, `trainer_opening_state`, `trainer_try_move`, `trainer_get_progress`, `trainer_update_progress`, `trainer_get_review_due`, `trainer_get_weak_moves`, `trainer_get_stats`, `trainer_analyze_pgn_gaps`, etc.

**Collapse (post–Phase 2):** `analyzer_import_pgn`, `analyzer_get_game`, `analyzer_run_stockfish`, `analyzer_process_game`, `analyzer_tag_mistakes`, `analyzer_list_games` — coach uses `games_*` + `analysis_*` on single API.

**Rename (target names from §7):** all `trainer_*` game/platform tools → `games_*`; intelligence → `insights_*`; chat path → `coach_*` session tools if exposed.

**Keep as-is (rename only):** `search_opening_theory`, `parse_line_position`, `analyze_pawn_structure` → `analysis_analyze_structure` or fold into `analysis_analyze_position`; `verify_opening_move` → depends on prep/repertoire state API.

**Workflow tools:** `trainer_fetch_latest_game`, `trainer_sync_and_fetch_games`, `trainer_summarize_recent_openings` — keep as `workflow_*` composites.

Full 55-tool spreadsheet optional; generate during Phase 5.

### 13.4 Revised phase order (dependency-safe)

```
0 scaffold → 1 games+user → 2 analysis (+ pipeline split) → 3 insights
→ 4 prep → 5 agent+coach → 6 web+single API → 8 hardening
```

Phase 7 (courses/gaps) **deferred** — leave `opening_gaps.py`, `/gaps`, and course MCP tools as-is.

### 13.5 Optional module: `identity` (not a seventh product pillar)

If `account` grows (OAuth, sessions), extract `packages/identity/` later. Until then, **`/account` routes live under `games` or `shared/auth`** with register/login — do not block reorg on full auth.

### 13.6 Sprint 1 adjustment (unchanged scope, extra awareness)

Sprint 1 still **Phase 0 + Phase 1 only**. Add spike task: document `analysis_game_id` → future `analysis_run_id` mapping and list all `/analysis-api` call sites in opening-trainer for Phase 6.

---

*When starting implementation, open a branch `reorg/phase-0-scaffold` and work phase-by-phase with PRs per phase.*
