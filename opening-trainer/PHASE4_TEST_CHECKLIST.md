# Phase 4 — Unified Game Intelligence: Test Checklist

Phase 4 adds per-game **intelligence snapshots** (after Stockfish analysis), an aggregated **intelligence report**, and a **study queue** on the dashboard with deep links to games and opening gaps.

## Prerequisites

Run all three services:

```bash
# Terminal 1 — chessapp analyzer (port 8001)
cd backend && .venv/bin/uvicorn app.main:app --reload --port 8001

# Terminal 2 — opening trainer API (port 8000)
cd opening-trainer/backend && .venv/bin/uvicorn app.main:app --reload --port 8000

# Terminal 3 — opening trainer UI (port 3000)
cd opening-trainer && npm run dev
```

Environment:

- `chessapp/backend/.env`: `DATABASE_URL` (PostgreSQL), `STOCKFISH_PATH`, optional `LICHESS_TOKEN`
- `opening-trainer/backend/.env`: `DATABASE_URL=postgresql://…/opening_trainer`, `CHESSAPP_API_URL=http://127.0.0.1:8001`, `CHESSAPP_USER_ID=1`

Use PostgreSQL for the trainer (not SQLite) when running batch analysis — SQLite locks under parallel writes.

Restart both APIs after changing `DATABASE_URL`.

---

## 1. API health

| Step | Action | Expected |
|------|--------|----------|
| 1.1 | `curl http://127.0.0.1:8000/health` | `{"status":"ok"}` |
| 1.2 | `curl http://127.0.0.1:8001/health` (if exposed) | OK |
| 1.3 | Open `http://localhost:3000/dashboard` | Page loads without console errors |

---

## 2. Data setup (sync + analyze)

| Step | Action | Expected |
|------|--------|----------|
| 2.1 | Link Lichess or Chess.com on **Games** / account flow | Account connected |
| 2.2 | Sync at least **5–10** recent games | Games appear in library |
| 2.3 | **Analyze all** (or batch analyze ~10 games) | Progress completes; games show analyzed |
| 2.4 | Open one analyzed game | Stockfish eval bar + move list for full game |

> New analyses should build snapshots automatically. Older games analyzed before Phase 4 may need **Build snapshots** on the dashboard.

---

## 3. Intelligence report API

Replace `YOUR_CLIENT_ID` with the value from browser localStorage / dashboard footer.

| Step | Action | Expected |
|------|--------|----------|
| 3.1 | `curl "http://127.0.0.1:8000/api/profile/intelligence/report?client_id=YOUR_CLIENT_ID"` | JSON with `insights`, `study_queue`, counts |
| 3.2 | With **no** analyzed games | `games_analyzed: 0`, insight about syncing/analyzing |
| 3.3 | After analyzing games | `games_analyzed` > 0; `mistake_totals` populated when blunders exist |
| 3.4 | If `pending_snapshot` > 0 | `POST .../intelligence/rebuild-snapshots?client_id=...` | `rebuilt` > 0, then report shows `games_with_snapshot` increased |

---

## 4. Dashboard study queue (UI)

| Step | Action | Expected |
|------|--------|----------|
| 4.1 | Open **Dashboard** | **Study queue** section visible below stats |
| 4.2 | With analyzed + snapshotted games | Bullet **insights** (blunders, top opening, motifs) |
| 4.3 | Queue items | Each row has title, subtitle, action link |
| 4.4 | Click **critical moment** item | Navigates to `/games/{id}?ply=N`; board jumps to that ply |
| 4.5 | Click **repertoire gap** item | Navigates to `/gaps?game={id}`; PGN + side pre-filled |
| 4.6 | **Refresh** | Reloads report without full page reload |
| 4.7 | **Build snapshots (N)** (if shown) | Button runs rebuild; queue populates after refresh |

---

## 5. Per-game snapshot content (sanity)

Pick one game with clear mistakes:

| Step | Action | Expected |
|------|--------|----------|
| 5.1 | Re-analyze one game from game detail | Completes; snapshot stored on success |
| 5.2 | Report `top_openings` | Includes opening name from that game (or PGN header) |
| 5.3 | Report `top_motifs` | Non-empty if chessapp tagged themes (requires enriched fetch) |
| 5.4 | Early book exit insight | Appears when multiple games left master book before move 8 |

---

## 6. Regression checks

| Step | Action | Expected |
|------|--------|----------|
| 6.1 | Single-game analyze still works | Background job; polling; no 500 hang |
| 6.2 | Batch analyze queues N games | Message shows queue size; parallelism per `ANALYSIS_MAX_PARALLEL` |
| 6.3 | Eval bar on game page | Full-game eval; board aligned |
| 6.4 | Opening gaps manual PGN | Still works without `?game=` param |
| 6.5 | Train / SRS / courses | Unchanged |

---

## 7. Failure modes

| Scenario | Expected behavior |
|----------|-------------------|
| Chessapp (8001) down | Analyze fails with clear message; report shows 0 analyzed |
| Stockfish missing | 503-style error on analyze |
| Games analyzed before Phase 4 | `pending_snapshot` > 0 until **Build snapshots** or re-analyze |
| Lichess token missing | Snapshots still work; book-exit may be weaker without explorer enrich |

---

## Sign-off

- [ ] Report API returns sensible aggregates for my account  
- [ ] Study queue links work (game ply + gaps)  
- [ ] Snapshots build on new analysis and via rebuild  
- [ ] No regressions on sync, batch analyze, or game viewer  

When all boxes pass, Phase 4 is ready to merge. Next milestone (Phase 5): Tool API / MCP exposure per `Execution_doc.md`.
