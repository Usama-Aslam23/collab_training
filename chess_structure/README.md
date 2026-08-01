# chess_structure

FEN-based pawn structure analysis. Features depend only on **pawn placement**, not move order or opening names.

**Official taxonomy only** — the numbered list from your simplifychess outline. Legacy labels (`open_center`, `boleslavsky_wall`, `isolated_queens_pawn`, etc.) are removed; classifier `id`s match `catalog.py`.

Rules below are from `chess_structure/structures/` (catalog-linked prose; RAG index in `index/structure_chunks.jsonl`). **Verify each block** before locking detectors.

```python
from chess_structure import analyze_position, extract_position_features, classify_structures, catalog_summary
```

Run tests (positions and expectations live in `tests/positions.txt`):

```bash
PYTHONPATH=. backend/venv/bin/python -m pytest chess_structure/tests/ -v
```

---

## Source files (`structures/`)

| File | Maps to (your #) |
|------|------------------|
| `queens_gambit_family_isolani.txt` | 1 Isolani |
| `hanging_pawns.txt` | 2 Hanging Pawns |
| `caro_formation.txt` | 3 Caro-Kann Formation |
| `slav_formation.txt` | 4 Slav Formation |
| `orthodox_exchange_carlsbad.txt` | 5 Carlsbad (= Orthodox Exchange) |
| `stonewall_formation.txt` | 6 Stonewall |
| `maroczy_bind_hedgehog.txt` | 10 Hedgehog, 11 Maróczy |
| `scheveningen.txt` | Scheveningen (misc / Sicilian) |
| `dragon.txt` | Dragon (misc; opening-focused source) |
| `boleslavsky_hole.txt` | Sicilian Najdorf / Boleslavsky **hole** (not KID wall) |
| `boleslavsky_wall.txt` | KID “Boleslavsky Wall” / Open KID (different from hole) |
| `panov_formation.txt` | Panov |
| `d5_chain.txt` | d5 chain (related to French / KID themes) |
| `e5_chain.txt` | e5 chain |
| `rauzer_formation.txt` | KID Rauzer / Exchange KID |
**Not in `structures/` yet:** Grünfeld Centre (#7), Najdorf Type I/II (#8–9), Benoni (#12–13), KID Types I–III / Open KID (#14–17), French Types I–III (#19–21), 3-3 vs 4-2, Benko, Closed Ruy Lopez, Lopez Formation, Various.

---

## Family One — d4 and …d5

### 1. The Isolani
**Source:** `structures/queens_gambit_family_isolani.txt`

| Side | Pawn rules (detection) |
|------|-------------------------|
| **Side with isolani** | Exactly one pawn on the **d-file** |
| | **No** friendly pawns on **c-file** or **e-file** (any rank) |
| **Typical White** | `d4` (also noted: `d5` with reversed colors) |
| **Notes** | b/e pawns exchanged away; c5 pawn on c-file does not remove “isolani” character per source |

**Implemented:** `isolani` — matches ideas file; verify reversed-color / `d5` cases if needed.

---

### 2. Hanging Pawns
**Source:** `structures/hanging_pawns.txt`, `ideas/hangingpawns.txt`

| Side | Pawn rules (detection) |
|------|-------------------------|
| **Side with hanging pair** | Pawns on **c-file and d-file** (usually `c4`+`d4` White) |
| | **No** friendly pawns on **b-file** or **e-file** |
| | Pair is separated from all other friendly pawns |
| **Notes** | Can be colors reversed (`c5`+`d5` Black); often arises from Isolani via …Nxd5 |

**Implemented:** `hanging_pawns` — requires advanced rank + c–d or d–e pair; confirm only **c+d** (not d+e) if that matches your intent.

---

### 3. Caro-Kann Formation
**Source:** `structures/caro_formation.txt`, `ideas/caro-kann.txt`

| Side | Pawn rules (detection) |
|------|-------------------------|
| **Black** | **`c6`**, **`e6`** (`…b7-c6` + `…e6-f7` spine) |
| **White** | **No pawn on the e-file** (only structural requirement for White) |
| **vs Slav** | Slav has White **`e2`/`e3`** and no c-pawn; Caro has no White e-pawn |

**Implemented:** `caro_kann_formation` — Black spine + White without an e-pawn.

---

### 4. Slav Formation
**Source:** `structures/slav_formation.txt`, `ideas/slav_strcture.txt`

| Side | Pawn rules (detection) |
|------|-------------------------|
| **Black** | **`c6`**, **`e6`** |
| **White** | Pawn on **`e2` or `e3`**; **no pawn on c-file** |
| **vs Caro** | Caro has **no** White e-pawn; Slav has **e2/e3** |

**Implemented:** `slav_formation`.

---

### 5. The Carlsbad Formation (= Orthodox Exchange)
**Source:** `structures/orthodox_exchange_carlsbad.txt`, `ideas/carlsbad.txt`

| Side | Pawn rules (detection) |
|------|-------------------------|
| **White** | **`d4`**, **`e3`**; **no c-pawn** |
| **Black** | **`c6`**, **`d5`**; **no e-pawn** on board (not an e6 structure) |
| **Optional** | Black `c7` may later go to `c6`; chains “point” to opposite wings |
| **Plans (not detection)** | White minority attack `b4-b5`; Black …`c6-c5` or kingside play |

**Implemented:** `carlsbad` — **verify** against your FEN; ideas file also allows `d5-c7` for Black.

---

### 6. Stonewall
**Source:** `structures/stonewall_formation.txt`

| Side | Pawn rules (detection) |
|------|-------------------------|
| **Black (usual)** | Inverted triangle: **`d5`**, **`e6`**, **`f5`** |
| **White (reversed)** | Mirror: **`d4`**, **`e3`**, **`f4`** (ideas in codebase used `c3` wall — **confirm** vs source `f4-e3-d4`) |
| **Weakness** | **`e5`** hole (no pawn defends e5) |

**Implemented:** `stonewall` — triangle **`d5,e6,f5`** (Black) / **`d4,e3,f4`** (White) and wall **`f4,e3,d4,c3`** variant.

---

### 7. Grünfeld Centre
**Source:** not in `structures/` yet.

**Status:** planned — add file + rules when you share details.

---

## Family Two — Open Sicilian

### 8–9. Najdorf Type I / II
**Source:** `structures/boleslavsky_hole.txt` (Najdorf / typical Sicilian e5 structure)

| Side | Pawn rules (detection) |
|------|-------------------------|
| **Open Sicilian** | Black **c-pawn exchanged** for White **d-pawn** |
| **Black** | **`e5`** (creates **d5 hole**), **`d6`** (backward) |
| **Key square** | **d5** empty / contested — game revolves around d5 |
| **Plans** | White often `Nd5`; Black …`d5` break; opposite-side castling common |

**Implemented:** `najdorf_type_i` (d5 hole) and `najdorf_type_i_i` (White pawn on d5).

---

### 10. The Hedgehog
**Source:** `structures/maroczy_bind_hedgehog.txt` (Hedgehog section)

| Side | Pawn rules (detection) |
|------|-------------------------|
| **Black spine** | **`a6`**, **`b6`**, **`d6`**, **`e6`** (c-pawn often traded) |
| **White (vs Maróczy)** | Often **`c4`**, **`e4`** with bind on d5 |
| **Breaks** | …`b5`, …`d5` |

**Implemented:** `hedgehog` — matches spine squares.

---

### 11. The Maróczy
**Source:** `structures/maroczy_bind_hedgehog.txt`

| Side | Pawn rules (detection) |
|------|-------------------------|
| **White** | **`c4`** and **`e4`** (after …`cxd4`); **no White d-pawn** |
| **Black** | Single **d-pawn on d6 or d7** (not d5) |
| **Squares** | White controls **d5**; weak **d4** for White |
| **Not** | Same as Hedgehog spine (no a6-b6-d6-e6 requirement) |

**Implemented:** `maroczy` — White `c4`+`e4`, no White d-pawn, Black d-anchor on d6/d7.

---

## Family Three — Benoni

### 12. Asymmetric Benoni / 13. Symmetric Benoni
**Source:** not in `structures/` yet.

**Status:** planned.

---

## Family Four — King's Indian

### 14–17. KID Type I, II, III, Open KID
**Source:** not split in folder; see `rauzer_formation.txt`, `d5_chain.txt`, `e5_chain.txt`, `boleslavsky_wall.txt`.

**Status:** planned — need per-type pawn templates.

---

### 18. KID Complex
**Source:** your spec + `ideas` / chains; **not** the same as `boleslavsky_wall.txt`.

| Side | Pawn rules (your verification) |
|------|-------------------------------|
| **White** | **`c4`**, **`d5`**, **`e4`** |
| **Black** | **`d6`**, **`e5`** |

**Implemented:** `kid_complex` — matches your rules (White c4+d5+e4 / Black d6+e5).

**Also in folder — `boleslavsky_wall.txt` (KID Open / different structure):**

| Side | Pawn rules (from file) |
|------|-------------------------|
| **White** | **`c4`**, **`e4`** (d-pawn exchanged) |
| **Black** | Similar to Maróczy bind family; space fight, not d5+e4 lock |

Treat as separate label when you assign #18 vs “Boleslavsky Wall” naming.

---

### Rauzer Formation (related KID Exchange)
**Source:** `structures/rauzer_formation.txt`

| Side | Pawn rules (detection) |
|------|-------------------------|
| **White** | **`c4`**, **`e4`**; **no d-pawn** |
| **Black** | **`c6`**, **`e5`**; **no d-pawn** |
| **Imbalance** | White c-pawn advanced vs Black c6 |

**Implemented:** not as `rauzer` id — planned.

---

## Family Five — French

### 19. French Type I (Advance / wedge)
**Source:** your spec; `e5_chain.txt` / `d5_chain.txt` for chain play; `ideas` TBD for three types.

| Side | Pawn rules (your verification) |
|------|-------------------------------|
| **White** | **`d4`**, **`c3`**, **`e5`** (wedge; traps Black LSB behind …e6) |
| **Black** | **`e6`**, **`d5`** |

**Implemented:** `french_type_i` — matches.

---

### 20–21. French Type II / III
**Source:** not in `structures/` yet.

**Status:** planned.

---

## Miscellaneous (from your list)

### Scheveningen
**Source:** `structures/scheveningen.txt`

| Side | Pawn rules (detection) |
|------|-------------------------|
| **White** | **`e4`** (Open Sicilian: d-pawn exchanged) |
| **Black** | **`d6`**, **`e6`** (typical skeleton: …`a7,b7,d6,e6,f7,g7,h7`) |
| **Plans** | Black …`d5` / …`e5`; White pressure on d6 |

**Implemented:** `scheveningen` — White e4 + Black d6+e6; excludes full Hedgehog spine.

---

### Dragon Formation
**Source:** `structures/dragon.txt` (mostly opening moves)

| Side | Pawn rules (detection) |
|------|-------------------------|
| **Black** | **`d6`**, **`g6`**, **`h7`**; **bishop g7** (fianchetto) |
| **Open Sicilian** | …`cxd4` exchange |

**Implemented:** `dragon` — pawns + Bg7.

---

### Panov Formation
**Source:** `structures/panov_formation.txt`

| Side | Pawn rules (detection) |
|------|-------------------------|
| **Exchange** | Black **c-pawn** for White **e-pawn** |
| **White** | **`d4`**, advanced **`c5`** (space) |
| **Black breaks** | …`b6`, …`e6-e5` |

**Implemented:** `panov` (White and reversed Black orientation).

---

### d5 chain / e5 chain
**Source:** `structures/d5_chain.txt`, `structures/e5_chain.txt`

| Structure | Pawn skeleton |
|-----------|----------------|
| **d5 chain** | White **`d5`**←**`e4`** (often **`c4`**); Black **`e5`**, **`d6`** |
| **e5 chain** | White **`e5`**←**`d4`**; Black **`d6`**, **`d5`** |
| **Principle** | Attack base of opponent’s chain; opposite-flank attacks |

**Implemented:** not as separate ids (partial overlap with French Advance / KID themes).

---

## Feature layer (`extract_position_features`)

| Field | Meaning |
|-------|---------|
| `white_pawns` / `black_pawns` | All pawn squares |
| `isolated_pawns_*` | No friendly pawn on adjacent files |
| `doubled_pawns_*` | 2+ pawns on same file |
| `pawn_chains_*` | Diagonal chains (`c4-d5`) |
| `open_files` / `semi_open_*` | File occupancy |
| `passed_pawns_*` / `backward_pawns_*` | Passed: no blocker ahead; backward: no pawn defender and push blocked by enemy pawn on push square or adjacent file one rank forward |
| `hanging_pawn_pairs_*` | Advanced c–d / d–e, no b/e support |
| `center_locked` | Mutual central blockade heuristics |
| `pawn_majorities` | Queenside vs kingside counts |

---

## Confidence scores

Each structure hit includes a **`confidence`** field between **0 and 1**. It is **not** a model probability from training data — it is a **hand-tuned weight** per detector that means roughly:

- **How strict / distinctive** the pawn skeleton is (e.g. Hedgehog spine → **0.9**, reversed Scheveningen → **0.78**).
- **How to rank overlaps** when several structures match one position: `classify_structures()` sorts hits by `confidence` descending; `analyze_position()` uses the top hit as `primary_structure`.

You can treat it as “relative strength of fit” for ordering only, not as ground-truth likelihood.

---

## Implementation status (quick reference)

| Your # | Name | Classifier `id` | Status |
|--------|------|-----------------|--------|
| 1 | Isolani | `isolani` | implemented |
| 2 | Hanging Pawns | `hanging_pawns` | implemented |
| 3 | Caro-Kann Formation | `caro_kann_formation` | implemented |
| 4 | Slav Formation | `slav_formation` | implemented |
| 5 | Carlsbad | `carlsbad` | implemented |
| 6 | Stonewall | `stonewall` | implemented (White f4–c3 wall; verify vs Black …f5 triangle) |
| 7 | Grünfeld Centre | `grunfeld_centre` | planned |
| 8–9 | Najdorf I/II | `najdorf_type_i`, `najdorf_type_i_i` | implemented |
| 10 | Hedgehog | `hedgehog` | implemented |
| 11 | Maróczy | `maroczy` | implemented |
| 12–13 | Benoni | `asymmetric_benoni`, `symmetric_benoni` | planned |
| 14–17 | KID types | `kid_type_i` … `open_kid` | planned (#17 `open_kid` implemented) |
| 18 | KID Complex | `kid_complex` | implemented |
| 19 | French Type I | `french_type_i` | implemented |
| 20–21 | French II/III | `french_type_ii`, `french_type_iii` | planned |
| — | Scheveningen | `scheveningen` | implemented |
| — | Dragon | `dragon` | implemented |
| — | Panov | `panov` | implemented |
| — | Benko, Ruy, Lopez, 3-3 vs 4-2, Various | see `catalog.py` | planned |

Use `catalog_summary()` or `OFFICIAL_STRUCTURE_IDS` in code for the full list.
