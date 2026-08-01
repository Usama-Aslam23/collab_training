# Chessapp MCP Server

Exposes **Opening Trainer** (`:8000`) and **Chessapp Analyzer** (`:8001`) HTTP APIs as [MCP](https://modelcontextprotocol.io) tools for Cursor, Claude Desktop, and other agents.

The MCP layer is **orchestration only** — it validates inputs, calls your internal APIs, and returns JSON. No chess logic lives here.

## Setup

```bash
cd mcp
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Ensure both APIs are running:

```bash
# Trainer
cd opening-trainer/backend && .venv/bin/uvicorn app.main:app --reload --port 8000

# Analyzer
cd backend && .venv/bin/uvicorn app.main:app --reload --port 8001
```

## Cursor configuration

Add to **Cursor Settings → MCP** (or merge into `~/.cursor/mcp.json`):

```json
{
  "mcpServers": {
    "chessapp": {
      "command": "/Users/you/chessapp/mcp/.venv/bin/python",
      "args": ["-m", "chessapp_mcp"],
      "cwd": "/Users/you/chessapp/mcp",
      "env": {
        "OPENING_TRAINER_API_URL": "http://127.0.0.1:8000",
        "CHESSAPP_API_URL": "http://127.0.0.1:8001",
        "CHESSAPP_USER_ID": "1",
        "DEFAULT_CLIENT_ID": "your-study-client-id-from-browser"
      }
    }
  }
}
```

Replace paths and `DEFAULT_CLIENT_ID` (from the trainer dashboard / localStorage `study_client_id`).

## Environment variables

| Variable | Default | Purpose |
|----------|---------|---------|
| `OPENING_TRAINER_API_URL` | `http://127.0.0.1:8000` | Trainer FastAPI |
| `CHESSAPP_API_URL` | `http://127.0.0.1:8001` | Analyzer FastAPI |
| `CHESSAPP_USER_ID` | `1` | User id for analyzer PGN import |
| `DEFAULT_CLIENT_ID` | — | Optional default for trainer tools |

## Tools (summary)

### Trainer — study

| Tool | API |
|------|-----|
| `trainer_list_courses` | GET `/api/courses` |
| `trainer_get_course` | GET `/api/courses/{id}` |
| `trainer_get_line` | GET `/api/lines/{id}` |
| `prep_list_lines` | GET `/api/prep/lines` |
| `prep_get_line` | GET `/api/prep/lines/{id}` |
| `prep_create_line` | POST `/api/prep/lines` |
| `prep_update_line` | PATCH `/api/prep/lines/{id}` |
| `prep_delete_line` | DELETE `/api/prep/lines/{id}` |
| `prep_import_pgn` | POST `/api/prep/pgn/import` |
| `prep_export_pgn` | GET `/api/prep/lines/{id}/export.pgn` |
| `prep_opening_state` | POST `/api/prep/lines/{id}/state` |
| `trainer_opening_state` | POST `/api/opening/state` |
| `trainer_try_move` | POST `/api/moves/try` |
| `trainer_get_progress` | GET `/api/progress` |
| `trainer_update_progress` | POST `/api/progress` |
| `trainer_get_review_due` | GET `/api/review/due` |
| `trainer_get_weak_moves` | GET `/api/moves/weak` |
| `trainer_get_stats` | GET `/api/stats` |
| `trainer_analyze_pgn_gaps` | POST `/api/opening/analyze-pgn` |

### Trainer — profile & intelligence

| Tool | API |
|------|-----|
| `trainer_get_dashboard` | GET `/api/profile/dashboard` |
| `trainer_set_daily_goal` | PATCH `/api/profile/settings` |
| `trainer_get_intelligence_report` | GET `/api/profile/intelligence/report` |
| `trainer_rebuild_intelligence_snapshots` | POST `/api/profile/intelligence/rebuild-snapshots` |

### Trainer — synced games (fetch & summarize)

| Tool | Purpose |
|------|---------|
| **`trainer_fetch_latest_game`** | **Pull from Chess.com/Lichess API**, return newest game + analysis |
| **`trainer_fetch_games`** | Latest N **cached** games only (no platform API) |
| **`trainer_sync_and_fetch_games`** | Sync from Lichess/Chess.com, then return those games |
| **`trainer_summarize_recent_openings`** | Opening frequency + summary text (+ optional intelligence) |
| `trainer_list_imported_games` | Full game list (alias; prefer `trainer_fetch_games`) |

| Tool | API |
|------|-----|
| `trainer_lookup_platform` | GET `/api/profile/platforms/lookup` |
| `trainer_delete_platform_account` | DELETE `/api/profile/platforms/{id}` |
| `trainer_list_platform_accounts` | GET `/api/profile/platforms` |
| `trainer_link_platform_account` | POST `/api/profile/platforms` |
| `trainer_sync_games` | POST `/api/profile/platforms/{id}/sync` |
| `trainer_list_imported_games` | GET `/api/profile/games` |
| `trainer_get_imported_game` | GET `/api/profile/games/{id}` |
| `trainer_get_game_analysis` | GET `/api/profile/games/{id}/analysis` |
| `trainer_run_game_analysis` | POST `/api/profile/games/{id}/analyze` |
| `trainer_run_batch_analysis` | POST `/api/profile/games/analyze-batch` |
| `trainer_get_batch_analysis_status` | GET `/api/profile/games/analysis-batch` |

### Analyzer

| Tool | API |
|------|-----|
| `analyzer_list_games` | GET `/api/games` |
| `analyzer_import_pgn` | POST `/api/games/import` |
| `analyzer_get_game` | GET `/api/games/{id}` |
| `analyzer_run_stockfish` | POST `/api/games/{id}/analyze` |
| `analyzer_get_opening` | GET `/api/opening` |
| `analyzer_process_game` | POST `/api/games/{id}/process` |
| `analyzer_tag_mistakes` | POST `/api/games/{id}/tag-mistakes` |
| `analyzer_lookup_external_profile` | GET `/api/external/profile` |
| `analyzer_list_connected_accounts` | GET `/api/users/{id}/connected-accounts` |
| `analyzer_predict_themes` | POST `/api/themes/predict` |
| *(coach)* `POST /api/analyze/fen/multipv` | Used by `verify_opening_move` (not a direct MCP tool) |

### Opening theory & coach position (Wikibooks RAG)

| Tool | Purpose |
|------|---------|
| `search_opening_theory` | Plans, named lines, theory-table move sequences. Returns `position` { fen, side_to_move, legal_moves_san } when the query has moves from `1.` |
| `parse_line_position` | Same FEN grounding without retrieval — use before claiming legal/illegal |
| `verify_opening_move` | Repertoire → theory lines → Lichess book → Stockfish; pass tool FEN only |
| `analyze_pawn_structure` | FEN → classifier hits + RAG excerpts from `structures/*.txt` (pass `query` for plan-focused chunks) |
| `search_structure_theory` | Query structure corpus; FEN filters to classified structures |

**Analyzer (pawn structure):** `GET /api/structure/analyze?position=<fen>&query=...`

**Index build:** `python scripts/build_structure_index.py` (required). Optional hybrid: `python scripts/build_structure_embeddings.py` (needs `OPENAI_API_KEY`).

**Coach workflow (move questions):**

1. Pre-compute (chat) runs opening search + pawn structure + move verification when the user sends a move list.
2. `search_opening_theory` with the **full move list** (include the last move in “what to play after …”).
3. Read `position.fen` and `position.side_to_move` from the result — never invent FEN.
4. `analyze_pawn_structure(position)` when structure theory is needed and not already in pre-compute.
5. For a concrete recommendation, `verify_opening_move(moves_text=…, move_san=…)`.
6. Optional: `analyzer_get_opening(position.fen)` for master-book stats.
7. `trainer_try_move` for a quick legality check on the same FEN.

Runtime docs for the model are **tool docstrings** + **`chat.py` `SYSTEM_PROMPT`** — this README is for humans.

### Health

- `trainer_health`, `analyzer_health`

## Example agent prompts

- **“Fetch my latest 10 games and summarize what openings I played.”**  
  → `trainer_summarize_recent_openings` with `limit=10`, `sync_first=true` if the cache may be stale.
- “Sync my last 20 blitz games from Lichess and analyze them.”  
  → `trainer_sync_and_fetch_games` then `trainer_run_batch_analysis`.
- “What’s in my study queue and top opening weaknesses?”  
  → `trainer_get_intelligence_report`.
- “Analyze this PGN against my Italian course as White.”  
  → `trainer_analyze_pgn_gaps`.
- “Save this line to my prep repertoire and add a comment on move 5.”  
  → `prep_create_line` or `prep_import_pgn`, then `prep_update_line` with `steps` including comments.
- “What should Black play after 1. e4 c5 2. c3 d5 3. exd5 Qxd5 4. d4?”  
  → `search_opening_theory` with that full line, then answer using `position.fen` (Black to move).

## Web chat (Opening Trainer UI)

The trainer backend exposes `POST /api/chat`, which runs OpenAI with the same MCP tool implementations (no stdio transport). Configure on **opening-trainer/backend**:

```env
OPENAI_API_KEY=sk-…
CHAT_MODEL=gpt-4o-mini
```

Open **Coach** in the Opening Trainer nav (`/chat`). The UI sends your `study_client_id` so tools can read your synced games and progress.

## Manual smoke test

```bash
cd mcp && .venv/bin/python -c "from chessapp_mcp.server import mcp; print(len(mcp._tool_manager._tools))"
```

With servers up, use Cursor’s MCP panel to call `trainer_health` and `trainer_get_intelligence_report`.
