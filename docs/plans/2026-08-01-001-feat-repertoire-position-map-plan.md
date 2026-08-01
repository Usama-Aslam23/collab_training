---
title: Repertoire Position Map - Plan
type: feat
date: 2026-08-01
topic: repertoire-position-map
artifact_contract: ce-unified-plan/v1
artifact_readiness: implementation-ready
product_contract_source: ce-brainstorm
execution: code
---

# Repertoire Position Map - Plan

## Goal Capsule

- **Objective:** Ship a personal, transposition-safe repertoire map built from the early moves of the player's games, with frequency, engine eval, and opening name/variation on every included position, updated incrementally as new games arrive, plus an opening-trainer browse UI.
- **Product authority:** Product Contract below (from ce-brainstorm); Planning Contract and Implementation Units define HOW.
- **Open blockers:** None.
- **Execution:** code
- **Stop conditions:** Do not implement weakness flags, gap suggestions, or sync-time partial analysis in this plan.
- **Tail ownership:** Implementer lands platform schema/service/API + trainer browse; backfill existing analyzed games before calling the map “live.”

---

## Product Contract

### Summary

Build a living repertoire map as an incremental position graph (not a move-path tree) from the first ~15–20 moves of each user game.
Nodes merge on shared positions so transpositions reunite; each relevant node carries reach counts, a non-empty engine eval, and an opening name/variation when theory can name that position; White and Black are separate maps.

### Problem Frame

Games already expand into ply sequences with positions and Stockfish analysis, and the product has name-level opening rollups plus a global Lichess book.
None of that answers “what do I actually play, how often, and at what eval?” as one navigable map that stays current when new games sync.
Without a shared position graph, later weakness finding and repertoire expansion have nothing durable to attach to.

### Key Decisions

- **v1 is map-only.** Weakness flags and expansion suggestions are deferred. (session-settled: user-directed — chosen over map+weaknesses or full loop: ship a trustworthy map before coaching layers)
- **Incremental position graph.** New games upsert into a persistent FEN-keyed graph rather than rebuilding on read or on a schedule. (session-settled: user-directed — chosen over on-read aggregation or periodic rebuild: easy updates and a foundation for later coaching)
- **Transpositions merge on position.** Paths that reach the same position share one node; edges are moves between positions. (session-settled: user-directed — chosen over move-sequence trees: required for correct repertoire topology)
- **Eval is mandatory on map positions.** Map update must obtain engine eval for early-move positions that lack one; blank eval nodes are not allowed. (session-settled: user-directed — chosen over “freq now, eval when analyzed”: map without eval is incomplete for the intended coaching arc)
- **Separate White and Black maps.** Each color the player plays is its own graph. (session-settled: user-approved — chosen over a single mixed-color graph: repertoire practice is color-asymmetric)
- **Opening name/variation on each node.** Tag the position from the theory catalog when that FEN is namable; do not roll up from game-level opening labels. (session-settled: user-directed — chosen over game-derived tags or both: node identity is position-based, so naming follows the position)
- **Later weakness definition (out of v1, reserved).** Significant eval drop that also leaves book, with book = theory catalog first then Lichess popularity. (session-settled: user-directed — chosen over results-only or eval-only weakness: stricter coaching signal)
- **Later expansion (out of v1, reserved).** Coverage gaps first, then concrete move suggestions. (session-settled: user-directed — chosen over suggestions-only or gaps-only)

```mermaid
flowchart TB
  G1["Game A: 1.d4 d5 2.e4 e5"] --> P["Shared position node"]
  G2["Game B: 1.e4 e5 2.d4 d5"] --> P
  P --> E["freq + eval + opening tag + outgoing moves"]
```

### Actors

- A1. Player — owns games and browses their White/Black repertoire maps
- A2. Map updater — applies new/updated games into the graph and ensures eval and opening tags on touched early positions
- A3. Engine analysis — supplies eval for positions missing it during map update
- A4. Opening theory catalog — supplies name/variation for positions it can identify

### Key Flows

- F1. Incorporate a new game
  - **Trigger:** A game is available to fold into the map (sync and/or analysis pipeline)
  - **Actors:** A2, A3, A4
  - **Steps:** Take the player's color perspective; walk the first ~15–20 full moves; upsert position nodes and move edges; increment reach/play stats; for any early position without eval, run engine eval before the upsert completes; attach opening name/variation from theory when the position is namable
  - **Outcome:** Map reflects the game; no new blank-eval nodes in the early window; namable positions carry opening tags
  - **Covered by:** R1, R2, R3, R5, R6, R7, R11

- F2. Browse the repertoire map
  - **Trigger:** Player opens White or Black map at a position (starting from the initial position for that color’s games)
  - **Actors:** A1
  - **Steps:** Show outgoing moves with frequency (and related aggregates); show eval for the current position (required after successful apply) and opening name/variation when theory can name it; navigating a move lands on the child position (shared across transpositions)
  - **Outcome:** Player can explore what they actually play with frequency, eval, and opening identity
  - **Covered by:** R1, R4, R5, R8, R11

### Requirements

**Graph model**

- R1. The map is a position graph keyed so that identical positions from different move orders are one node (transposition-safe).
- R2. Edges represent played moves between positions and carry how often that move was chosen from the parent in the player's games.
- R3. Depth covers the early opening only: about the first 15–20 full moves of each game (exact ply bound may be fixed in planning within that band).
- R4. The player has distinct White and Black maps.

**Stats, eval, and opening identity**

- R5. Each included position exposes how often it was reached in the player's games for that color map.
- R6. Each included position in the early window has a non-empty engine eval; map update must compute missing evals before accepting the position into the map.
- R7. When a game is re-processed, map stats must not double-count that game (idempotent apply / replace for that game).
- R11. Each included position is tagged with opening name and variation from the theory catalog when that position is namable; when theory cannot name it, the tag may be absent/unknown (out of book), not invented from unrelated game labels.

**Update and use**

- R8. The player can browse from a position to its played continuations with frequency, eval, and opening tag (when present) visible.
- R9. Adding new games updates only the positions and edges those games touch (incremental upsert), without requiring a full rebuild of the map.
- R10. v1 data must be sufficient to later attach (without remapping history): stricter weakness signals (significant eval drop + left hybrid book) and expansion (gaps + suggested moves).

### Acceptance Examples

- AE1. Transposition merge
  - **Covers:** R1, R5
  - **Given:** Two games for White that reach the same position via `1.d4 d5 2.e4 e5` and `1.e4 e5 2.d4 d5` within the depth window
  - **When:** Both are applied to the White map
  - **Then:** One shared node exists for that position with reach count reflecting both games

- AE2. Eval never blank
  - **Covers:** R6
  - **Given:** A newly synced game whose early positions have no prior engine eval
  - **When:** Map update runs for that game
  - **Then:** Every early-window position written for that apply has engine eval present before the update is considered complete

- AE3. Idempotent re-apply
  - **Covers:** R7
  - **Given:** A game already applied to the map
  - **When:** The same game is applied again without meaningful move-content change
  - **Then:** Reach and move frequencies for affected nodes do not increase a second time

- AE4. Incremental growth
  - **Covers:** R9
  - **Given:** An existing map from many games
  - **When:** One new game is applied
  - **Then:** Only nodes/edges on that game’s early path are created or updated

- AE5. Opening tag on node
  - **Covers:** R11
  - **Given:** A position in the early window that the theory catalog names (e.g. a known Sicilian / Caro structure)
  - **When:** That position is upserted into the map
  - **Then:** The node carries that opening name/variation; two games reaching it via transposition share the same tag on the shared node

### Success Criteria

- After applying a set of games, browsing White or Black shows a coherent early-move map with frequencies that match manual counting on a small fixture set.
- Transposing games share nodes as in AE1.
- No early-window map position is presented without eval after a successful apply.
- Namable positions show opening name/variation on the node.
- A second apply of the same game does not inflate counts.

### Scope Boundaries

**In v1**

- Personal repertoire position map (freq + eval + opening name/variation + continuations)
- Incremental updates from user games
- Separate White / Black maps
- Transposition-safe position identity
- Per-node opening tags from theory when namable

**Deferred for later**

- Weakness flags: significant eval drop that also leaves book (theory first, then Lichess popularity)
- Coverage-gap detection and concrete move suggestions to expand the repertoire
- Win-rate / results-based weakness ranking (especially at low sample sizes)
- Treating this as a global or multi-player opening explorer

**Outside this product's identity**

- Replacing authored prep/repertoire lines as the source of truth for intentional prep
- Replacing the existing name-level opening insights rollup (complementary, not a substitute for this map)

### Dependencies / Assumptions

- Player games with PGN (or equivalent move lists) are available in the platform.
- Engine analysis can be invoked for individual early positions during map update when eval is missing.
- The existing opening-theory catalog can classify positions by FEN/key for name/variation tags.
- Position identity for merging uses the product’s existing `fen_key` (first four FEN fields).
- Map depth is 40 plies (20 full moves), fixed in the Planning Contract.

### Outstanding Questions

**Deferred to Planning** — resolved in Planning Contract (see KTDs). Remaining non-blocking items live under Planning Contract → Open Questions.

### Sources / Research

- Existing per-game ply + `engine_analysis` pipeline and shared `positions` identity — building blocks for edges and eval, but no cross-game frequency graph today
- Opening-theory catalog / `opening_tree` classification — source for per-node name/variation tags in v1; Lichess book remains reserved for later hybrid “in book” weakness checks
- Insights `opening_tree` — ECO/name hierarchy over games; complementary to, not a substitute for, a move-level position map
- Prep/theory trees — authored lines without user frequency; different product object from this map

---

## Planning Contract

**Product Contract preservation:** unchanged R/A/F/AE IDs and product scope; planning added apply-timing, depth, UI surface, and storage/idempotency HOW decisions only.

### Key Technical Decisions

- **Apply after full game analysis.** Map upsert runs only when `insights_complete` is true for the imported game (post-`apply_analysis_result` in `analyze_imported_game`). (session-settled: user-directed — chosen over sync-time early-window Stockfish: simpler pipeline; evals already exist on early plies)
- **Include opening-trainer browse UI in v1.** Ship API + browse surface together. (session-settled: user-directed — chosen over API-only first: F2 is user-visible)
- **Depth = 40 plies (20 full moves).** Dedicated map cutoff, independent of `OPENING_MAX_PLY_NUMBER` (24) used for book enrichment. Caps the early window inside the product’s 15–20 full-move band at the high end.
- **Position key = existing `fen_key`.** First four FEN fields via `_normalize_fen` / `Position.fen_key` — same identity as analysis positions so transpositions and `engine_analysis` join cleanly.
- **Eval source = shared `engine_analysis`.** On apply, require eval/mate for each early position; if missing call `analyze_position_if_missing` before accepting the node (safety net even after full analysis).
- **Opening tag = deepest theory-catalog label for that fen.** Reuse `get_theory_nodes_by_fen` (and related theory helpers); store `opening_eco` + display name/hierarchy (variation lives in name/hierarchy fields the catalog already exposes). Do not use game-level `classify_opening_from_tree` alone, and do not use Lichess-EPD naming in v1 (reserved for later hybrid book checks).
- **Idempotency via per-game contribution rows + counters on apply.** Unique visit/move rows keyed by `(user, color, imported_game_id, …)`; node/edge aggregate counters are refreshed for touched keys on each apply. Re-apply deletes that game’s contribution rows then re-inserts — no double-count, no full-user rebuild.
- **Separate White/Black by `user_color`.** Graph partition key is `(user_id, color)` with `color ∈ {white, black}` from the player’s side in that game.
- **Home package: platform.** New models on `chessapp.shared.database.Base` (like snapshots); services under a new `chessapp.repertoire` (or `chessapp.insights.repertoire`) module; hook from `game_analysis_pipeline.analyze_imported_game`.

### High-Level Technical Design

```mermaid
flowchart LR
  IG[ImportedGame analyzed] --> Hook[analyze_imported_game after apply_analysis_result]
  Hook --> Apply[repertoire apply service]
  Apply --> Pos[positions + engine_analysis]
  Apply --> Theory[theory / EPD opening maps]
  Apply --> Graph[(visits + moves + aggregates)]
  UI[opening-trainer /repertoire] --> API[GET map node + children]
  API --> Graph
```

```mermaid
sequenceDiagram
  participant Worker
  participant Pipeline as analyze_imported_game
  participant Snap as apply_analysis_result
  participant Map as repertoire apply
  Worker->>Pipeline: analyze imported game
  Pipeline->>Pipeline: run_analysis_sync if needed
  Pipeline->>Snap: persist analysis_complete
  Snap-->>Pipeline: insights_complete true
  Pipeline->>Map: apply_game_to_map(user, color, game)
  Map->>Map: delete prior contributions for game
  Map->>Map: walk plies 0..40, ensure eval, tag opening
  Map->>Map: insert visit/move rows; refresh aggregates
```

### Assumptions

- Full analysis completion implies early-window positions normally already have eval; the map apply still verifies and fills gaps (R6).
- Personal game volumes keep contribution-row storage and per-game re-apply cheap.
- Start position and early plies use the same `fen_key` convention as PGN ingestion.
- Trainer already authenticates with `client_id` against platform APIs the same way insights do.

### Implementation Constraints

- Do not store the map as a prep-style move-path JSON tree (breaks transposition merge).
- Do not change `OPENING_MAX_PLY_NUMBER` semantics for book enrichment; map depth is separate.
- Do not rewrite insights opening_tree rollups or prep line storage in this work.
- Migrations follow platform alembic idempotent `_has_table` style after `20260706_0004`.

### Sequencing

1. U1 schema → U2 apply service → U3 analysis hook → U4 API → U5 trainer UI → U6 backfill
2. Tests for U2/U3 before UI polish; U5 can use fixture map data

### Open Questions

**Deferred to implementation (non-blocking)**

- Exact package module name (`repertoire` vs under `insights`)
- Nav placement in trainer chrome (link from insights vs top nav)
- Whether to persist a `map_apply_status` on the game/ledger for ops visibility when hook apply fails (rebuild endpoint remains the recovery path)

### Risks and Mitigations

| Risk | Mitigation |
|------|------------|
| Re-analysis double-counts | Contribution delete-before-insert keyed by `imported_game_id` (AE3) |
| Eval missing despite “complete” analysis | `analyze_position_if_missing` gate in apply; refuse commit if still missing |
| Theory nameless deep positions | Allow null tag (R11); do not invent from game opening |
| Backfill load on many games | Batch backfill job; reuse existing analysis evals; no full Stockfish if present |
| Hook failures fail analysis UX | Apply map in try/except after successful analysis commit; log and surface rebuild endpoint rather than failing the analysis response |

### System-Wide Impact

- **Players:** new browse surface for personal opening map
- **Analysis worker:** extra work after each successful analyzed game
- **DB:** new tables + indexes on `(user_id, color, fen_key)`
- **No change** to prep authorship or insights name rollups

---

## Implementation Units

### U1. Schema and models for repertoire map

- **Goal:** Persist transposition-safe map contributions and aggregates for `(user, color, fen_key)`.
- **Requirements:** R1, R2, R4, R5, R7, R10
- **Dependencies:** None
- **Files:**
  - create `platform/packages/chessapp/repertoire/models.py` (or equivalent under insights)
  - create `platform/alembic/versions/20260801_0005_repertoire_position_map.py`
  - modify model package `__init__` exports as needed
  - test: `platform/packages/chessapp/repertoire/tests/test_models_constraints.py`
- **Approach:** Tables for per-game visits and moves (unique on game + fen/move) plus aggregated node/edge counter rows keyed by `(user_id, color, fen_key)` / `(user_id, color, from_fen_key, move_uci)`, refreshed on apply for touched keys only. Include apply ledger fields as needed for skip-unchanged. FK to `users` and `imported_games` with CASCADE. Store opening_eco, opening_name (catalog display including variation path), eval_cp, mate_score on node aggregate. Keep `fen_key` joinable so later weakness/expand can attach without remapping history (R10).
- **Patterns to follow:** `platform/packages/chessapp/insights/models/game_insight_snapshot.py`; alembic `_has_table` guards in `20260527_0003_game_insight_snapshots.py`
- **Test scenarios:**
  - Happy path: create visit rows for two games sharing a fen_key; unique constraints allow both
  - Edge: duplicate `(imported_game_id, fen_key)` insert rejected
  - Edge: white and black partitions do not collide on same fen_key
  - Edge: schema exposes stable `(user_id, color, fen_key)` identity suitable for later attach (R10 checklist)
- **Verification:** Migration upgrades cleanly on empty and existing DB; models importable in platform app

### U2. Apply service (idempotent upsert + eval + opening tag)

- **Goal:** Fold one analyzed imported game into the correct color map through ply 40.
- **Requirements:** R1–R3, R5–R7, R9, R11; AE1–AE5; KTD: fen_key, depth 40, contribution idempotency, theory tags, eval from engine_analysis
- **Dependencies:** U1
- **Files:**
  - create `platform/packages/chessapp/repertoire/apply.py` (service)
  - create `platform/packages/chessapp/repertoire/opening_tag.py` (thin wrapper over theory/EPD maps)
  - test: `platform/packages/chessapp/repertoire/tests/test_apply_map.py`
- **Approach:** Resolve player color from imported game; load analysis `game_positions` ordered by ply; walk plies in `0..REPERTOIRE_MAP_MAX_PLY` (40). For each position: ensure `engine_analysis` via `analyze_position_if_missing`; resolve opening tag from theory catalog; delete existing contributions for this `imported_game_id` then insert visits/moves; refresh aggregate counters for touched keys only. Skip apply unless `game.analysis_complete` is true (DB flag set from `insights_complete(detail)`).
- **Execution note:** Implement core apply behavior test-first with in-memory/fixture positions before wiring the pipeline hook.
- **Patterns to follow:** `pgn_ingestion._normalize_fen`; `stockfish_analysis.analyze_position_if_missing`; `opening_tree.get_theory_nodes_by_fen`; `analysis/tests/test_opening_tree.py` fixture style
- **Test scenarios:**
  - Covers AE1. Two White games transpose into one fen_key → reach_count 2, one node; shared parent edge move counts match both games’ played moves (R2)
  - Covers AE2. Position missing eval → analyze_position_if_missing called; apply fails closed if still missing
  - Covers AE3. Apply twice same game → counts unchanged
  - Covers AE4. Second distinct game only touches its path keys
  - Covers AE5. Namable fen gets eco/name from theory; unknown fen has null tag
  - Edge: Black game writes only to black partition
  - Edge: Games shorter than 40 plies apply through end only
- **Verification:** Unit tests pass under `cd platform && pytest packages/chessapp/repertoire/tests/test_apply_map.py -q`

### U3. Hook map apply into analysis completion

- **Goal:** Every newly completed analysis updates the map without failing the analysis API on map errors.
- **Requirements:** R6, R7, R9; F1; KTD apply-after-full-analysis
- **Dependencies:** U2
- **Files:**
  - modify `platform/packages/chessapp/games/services/game_analysis_pipeline.py`
  - test: `platform/packages/chessapp/repertoire/tests/test_apply_hook.py` (and/or extend games pipeline tests)
- **Approach:** After successful `apply_analysis_result` + commit when `game.analysis_complete`, call apply service. Catch/log map failures so analysis still returns detail. Support re-run path so re-analysis re-applies idempotently.
- **Patterns to follow:** Existing post-commit side effects around analysis runs; worker path already uses `analyze_imported_game`
- **Test scenarios:**
  - Happy path: completed analysis invokes apply once
  - Integration: rerun analysis re-applies without inflating counts
  - Error path: apply raises → analysis response still succeeds; error logged
  - Edge: incomplete insights → apply not called
- **Verification:** Hook tests green; manual analyze of one imported game increases map node counts

### U4. Browse API

- **Goal:** Read a map node and its outgoing moves for a color + fen_key.
- **Requirements:** R4, R5, R8, R11; F2
- **Dependencies:** U1, U2
- **Files:**
  - create `platform/packages/chessapp/repertoire/router.py` (or insights sub-router)
  - modify `platform/packages/chessapp/api/main.py` to mount router
  - test: `platform/packages/chessapp/repertoire/tests/test_browse_api.py`
- **Approach:** `GET /api/repertoire/map?client_id=&color=&fen_key=` (default fen_key = start). Response: current node (reach, eval, opening eco/name), children `{san, uci, count, child_fen_key, child_eval?, child_opening?}`. Auth/client resolution mirrors insights.
- **Patterns to follow:** `platform/packages/chessapp/insights/router.py` client_id query style
- **Test scenarios:**
  - Happy path: after apply, start position returns expected child move counts
  - Edge: unknown fen_key returns empty node + empty children (200); document in OpenAPI
  - Edge: color filter isolates white vs black
  - Error: missing client_id → 422
- **Verification:** API tests pass; curl against local platform returns fixture shape

### U5. Opening-trainer browse UI

- **Goal:** Let the player explore White/Black maps on a board with move frequencies and opening labels.
- **Requirements:** R8, R4, R11; F2; KTD include UI in v1
- **Dependencies:** U4
- **Files:**
  - create `opening-trainer/app/repertoire/page.tsx`
  - create `opening-trainer/components/repertoire/` (board + move list)
  - modify `opening-trainer/lib/api.ts` (client helpers)
  - modify trainer nav/layout entry as needed
  - optional: light component test if the app already has a pattern; else smoke via manual
- **Approach:** Color toggle; board at current fen; list child moves sorted by count with %; show eval + opening name for current node; click move to navigate. Reuse `ChessBoardPanel` / board nav patterns from games/prep views. Do not use prep_tree JSON as storage.
- **Patterns to follow:** `opening-trainer/app/insights/page.tsx` data fetching; `ChessBoardPanel` from chess-board package; `lib/api.ts` request helper
- **Test scenarios:**
  - Happy path: with seeded API fixture, page shows child moves and opening label
  - Edge: empty map shows empty state CTA to analyze games
  - Edge: switching White/Black resets to start for that color
- **Verification:** Local trainer `/repertoire` navigates a fixture map; empty and populated states both readable

### U6. Backfill existing analyzed games

- **Goal:** Populate maps for games already `analysis_complete` without waiting for re-analyze.
- **Requirements:** R9, R7; Success Criteria
- **Dependencies:** U2, U3
- **Files:**
  - create admin/CLI or `POST /api/repertoire/rebuild?client_id=` endpoint
  - test: `platform/packages/chessapp/repertoire/tests/test_backfill.py`
- **Approach:** Iterate user’s analyzed imported games; call apply idempotently. Batch/limit to avoid timeouts; mirror insights rebuild-snapshots pattern.
- **Patterns to follow:** `opening-trainer` insights rebuild-snapshots API usage; games batch analyze patterns
- **Test scenarios:**
  - Happy path: two completed games backfilled → map matches dual apply
  - Edge: game already applied skipped or re-applied idempotently
  - Edge: incomplete analysis games ignored
- **Verification:** Backfill on a small fixture DB yields same graph as fresh analyze; documented how to run for a client

---

## Verification Contract

| Gate | Command / check | Applies to |
|------|-----------------|------------|
| Unit/apply tests | `cd platform && pytest packages/chessapp/repertoire/tests/ -q` | U1–U4, U6 |
| Platform suite smoke | `cd platform && pytest tests/ -q` (or existing targeted package tests if full suite is heavy) | regression |
| Manual API | Browse endpoint for start fen after analyzing one game | U4, U3 |
| Manual UI | `opening-trainer` `/repertoire` White/Black navigation | U5 |
| Migration | alembic upgrade on clean + existing platform DB | U1 |

Behavioral skill evaluation: not required (no agent prompt surface).

---

## Definition of Done

**Global**

- [ ] All Implementation Units U1–U6 complete with their verification signals
- [ ] Product acceptance examples AE1–AE5 covered by automated tests where marked
- [ ] No blank-eval nodes after successful apply
- [ ] Weakness/expand features not accidentally shipped
- [ ] Backfill path documented for existing analyzed games

**Per unit**

- U1: migration + constraints proven
- U2: AE1–AE5 tests green
- U3: hook fires on complete analysis; failures isolated
- U4: browse contract tested
- U5: trainer page usable for White/Black
- U6: backfill idempotent on fixture set
