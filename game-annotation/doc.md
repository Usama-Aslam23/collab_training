# Chess Position Feature Extraction Specification

## 1. Purpose

Build a deterministic position feature extraction layer that converts a chess position into structured, machine-readable facts.

This layer will later support:

- move comparison
- automatic game annotations
- coaching explanations
- tactical and strategic reasoning
- recurring weakness detection
- RAG retrieval
- MCP tools
- player profiling

The feature extractor must not generate prose or attempt to replace Stockfish.

Its purpose is to answer:

> What objectively exists in this position?

Not:

> Is this position good or bad?

---

# 2. Core Design

The pipeline should be:

text FEN + optional move history → validate position → extract raw chess features → return structured JSON 

Later systems will use the result:

text before position features + after position features → feature deltas → reason classification → LLM explanation 

---

# 3. Design Principles

## 3.1 Deterministic

The same position must always return the same result for features derived only from FEN.

History-dependent features may differ when move history is supplied.

## 3.2 Evidence-first

Every detected feature should include supporting evidence.

Bad:

json {   "king_safety": "bad" } 

Better:

json {   "enemy_attackers": ["h4_queen", "c5_bishop"],   "attacked_zone_squares": ["f2", "g2", "h2"],   "open_files_near_king": ["g"] } 

## 3.3 No arbitrary scores initially

Do not return:

json {   "initiative": 78,   "king_safety": 42 } 

until the underlying signals have been tested and calibrated.

Return raw facts first.

## 3.4 Modular

Each feature group should be independently callable and testable.

Examples:

text extract_material_features() extract_piece_safety_features() extract_king_safety_features() extract_pawn_features() extract_mobility_features() 

## 3.5 Context-aware

Some features require only FEN.

Others require:

- PGN history
- current ply
- engine lines
- opening or structure context

Do not infer history-dependent facts from FEN alone.

---

# 4. Inputs

The primary input should include:

json {   "fen": "...",   "move_history": [],   "ply": 0 } 

Only fen should be required.

Optional fields:

text move_history game_id position_id ply side_played previous_fen next_fen 

---

# 5. Top-Level Output

Recommended output shape:

json {   "fen": "...",   "side_to_move": "white",   "game_phase": {     "phase": "middlegame",     "evidence": []   },   "material": {},   "piece_safety": {},   "pawn_structure": {},   "files": {},   "king_safety": {},   "development": {},   "mobility": {},   "activity": {},   "forcing_moves": {},   "coordination": {},   "center": {},   "space": {},   "tactical_basics": {} } 

Return empty collections when a feature is absent.

Do not return null unless the feature cannot be determined.

---

# 6. Basic Position State

Extract:

- side to move
- fullmove number
- halfmove clock
- castling rights
- en passant square
- legal move count
- check
- checkmate
- stalemate
- insufficient material
- repetition information only if game history exists

Example:

json {   "side_to_move": "white",   "fullmove_number": 18,   "halfmove_clock": 2,   "is_check": false,   "is_checkmate": false,   "is_stalemate": false,   "legal_move_count": 31 } 

---

# 7. Game Phase

Use a simple deterministic phase classifier.

Do not use only the move number.

Consider:

- queen presence
- total non-pawn material
- number of minor pieces
- number of rooks
- fullmove number

Suggested initial logic:

## Opening

Classify as opening when:

- fullmove number is relatively low
- most minor pieces remain
- queens remain
- significant development is incomplete

## Endgame

Classify as endgame when one or more apply:

- both queens are gone
- non-pawn material is below a configured threshold
- very few minor and major pieces remain

## Middlegame

Everything else.

Output evidence:

json {   "phase": "endgame",   "evidence": [     "both queens are absent",     "only two rooks and one minor piece remain"   ] } 

This phase will later gate structural labels.

---

# 8. Material Features

## 8.1 Piece Inventory

Return piece counts by type and side.

json {   "white": {     "pawns": 7,     "knights": 2,     "bishops": 1,     "rooks": 2,     "queens": 1   } } 

## 8.2 Material Values

Use configurable default values:

text pawn = 100 knight = 320 bishop = 330 rook = 500 queen = 900 king = 0 

Return:

json {   "white_score_cp": 3770,   "black_score_cp": 3670,   "difference_cp_white_perspective": 100 } 

## 8.3 Material Imbalances

Detect:

- bishop pair
- rook versus two minor pieces
- queen versus multiple pieces
- exchange advantage
- extra pawn
- opposite-colored bishops
- same-colored bishops
- knight versus bishop

Example:

json {   "bishop_pair": {     "white": true,     "black": false   },   "imbalances": [     {       "type": "bishop_pair_advantage",       "side": "white"     }   ] } 

---

# 9. Piece Safety

This should be one of the first fully implemented feature groups.

For every non-king piece, extract:

- square
- piece type
- color
- enemy attackers
- friendly defenders
- attacker count
- defender count
- whether attacked
- whether undefended
- whether pinned
- whether attacked by a lower-value piece
- available legal retreat squares where possible

## 9.1 Undefended Piece

A piece is undefended when:

text friendly defender count = 0 

This does not mean the piece is tactically lost.

## 9.2 Loose Piece

For the initial version:

text loose = undefended 

Later this can include insufficiently defended pieces.

## 9.3 Conservative Hanging Piece

Initial rule:

text attacked by enemy AND no friendly defenders 

Exclude kings.

Example:

json {   "square": "e4",   "piece": "pawn",   "color": "white",   "attackers": [     {       "square": "f6",       "piece": "knight"     }   ],   "defenders": [],   "attacked": true,   "undefended": true,   "hanging": true } 

## 9.4 Attacked by Lower-Value Piece

Detect cases such as:

- pawn attacks knight
- knight attacks rook
- bishop attacks queen

This is useful for tempo and tactical pressure.

Do not automatically call it a win of material.

## 9.5 Pinned Pieces

Use the board legality rules to detect absolute pins to the king.

Return:

json {   "square": "f6",   "piece": "knight",   "pinned_to_king": true } 

Relative pins can be added later.

---

# 10. Pawn Structure Features

## 10.1 Pawn Squares

Return all pawn squares by side.

json {   "white_pawns": ["a2", "b2", "c4", "d4"],   "black_pawns": ["a7", "b7", "c6", "d5"] } 

## 10.2 Doubled Pawns

A file contains doubled pawns when a side has two or more pawns on the same file.

json {   "side": "white",   "file": "c",   "squares": ["c2", "c3"] } 

## 10.3 Tripled Pawns

Handle this through the same structure.

json {   "file": "c",   "count": 3 } 

## 10.4 Isolated Pawns

A pawn is isolated when there are no friendly pawns on either adjacent file.

This is a raw feature.

Do not automatically label every isolated d-pawn as an IQP structure.

## 10.5 Pawn Islands

A pawn island is a continuous group of occupied pawn files.

Example:

text white pawns on a, b, c, f, g 

Produces:

json {   "count": 2,   "islands": [     ["a", "b", "c"],     ["f", "g"]   ] } 

## 10.6 Passed Pawns

A pawn is passed when no enemy pawn exists:

- on the same file ahead
- on either adjacent file ahead

Direction depends on color.

Return:

json {   "square": "d5",   "side": "white",   "distance_to_promotion": 3 } 

## 10.7 Connected Passed Pawns

Passed pawns on adjacent files should be tagged as connected.

## 10.8 Supported Pawns

A pawn is supported when another friendly pawn attacks its square.

Example:

text white pawn on d4 supported by white pawn on c3 

## 10.9 Pawn Chains

Return support relationships.

json {   "pawn": "d4",   "supported_by": ["c3"] } 

## 10.10 Pawn Majorities

Count pawns in:

text queenside = a, b, c files center = d, e files kingside = f, g, h files 

Return relative counts:

json {   "queenside": {     "white": 3,     "black": 2,     "majority": "white"   } } 

Do not automatically claim that a majority is advantageous.

## 10.11 Center State

Detect:

- open center
- closed center
- semi-open center
- locked pawn chain
- no central pawns

Initial logic may consider pawn occupancy and direct pawn contact on d/e files.

---

# 11. Open and Semi-Open Files

For every file:

## Open File

text no white pawn AND no black pawn 

## White Semi-Open File

text no white pawn AND at least one black pawn 

## Black Semi-Open File

text no black pawn AND at least one white pawn 

Output:

json {   "open_files": ["c"],   "white_semi_open_files": ["e"],   "black_semi_open_files": ["f"] } 

---

# 12. Rook Activity Features

Detect:

- rook on open file
- rook on semi-open file
- rook on seventh rank
- rook behind passed pawn
- connected rooks
- doubled rooks on a file
- rook trapped behind own pawns

Example:

json {   "white_rooks_on_open_files": [     {       "square": "c1",       "file": "c"     }   ] } 

Connected rooks require:

- same rank or file
- no pieces between them

Do not assume connected rooks are always strategically useful.

---

# 13. King Safety Features

Do not begin with a single score.

Extract separate evidence.

## 13.1 King Location

Return king square.

## 13.2 Castled Status

Infer:

text white king on g1 = kingside white king on c1 = queenside black king on g8 = kingside black king on c8 = queenside 

Otherwise return unknown or uncastled.

This is only a position-based inference.

## 13.3 King Zone

King zone consists of:

- king square
- all adjacent valid board squares

Optional later extension:

- one additional forward rank

## 13.4 Enemy Attacks Into King Zone

For every king-zone square:

- count enemy attackers
- return attacked squares
- return distinct attacking pieces

Example:

json {   "attacked_zone_squares": ["f2", "h2"],   "enemy_attackers": [     {       "square": "c5",       "piece": "bishop"     },     {       "square": "h4",       "piece": "queen"     }   ] } 

## 13.5 Friendly King-Zone Defenders

Return friendly pieces defending king-zone squares.

## 13.6 Pawn Cover for Castled Kings

Kingside expected cover:

text white: f2, g2, h2 black: f7, g7, h7 

Queenside expected cover:

text white: a2, b2, c2 black: a7, b7, c7 

Return:

- expected cover
- present pawns
- missing pawns
- advanced pawns

## 13.7 Pawn Cover for Uncastled Kings

Do not assume standard castled shield squares.

Instead:

- examine friendly pawns in the king zone
- examine friendly pawns one rank in front of the king
- examine open files around the actual king square

## 13.8 Open Files Near King

Check:

- king file
- adjacent files

Return open and semi-open files.

## 13.9 Central King

Tag a king as centrally placed when:

- king is on d or e file
- queens remain
- game is not classified as endgame

Return this as evidence, not automatically as a mistake.

## 13.10 Legal Checks Available

Count legal checking moves for the attacking side.

This requires generating legal moves for the relevant side.

If evaluating both sides from one FEN, use a safe board-copy method rather than corrupting turn state.

---

# 14. Development Features

Development is partly history-dependent.

## 14.1 From FEN

Detect:

- minor pieces still on original squares
- king still in center
- castling rights
- connected rooks
- blocked bishops
- central pawns unmoved if still on home squares

## 14.2 From PGN History

When history is available, detect:

- when each piece first moved
- repeated movement of the same minor piece
- early queen moves
- early rook moves
- castling ply
- loss of castling rights
- tempo spent moving the same piece repeatedly

Example:

json {   "white": {     "developed_minors": ["b1->c3", "g1->f3", "f1->c4"],     "undeveloped_minors": ["c1"],     "castled": true,     "castling_ply": 13,     "early_queen_moves": 1,     "repeated_minor_moves": []   } } 

Do not infer repeated movement from current square alone.

---

# 15. Mobility Features

Mobility should be piece-level first.

For each piece, return:

- attacked squares
- empty reachable squares
- capturable enemy squares
- mobility count
- center squares reached
- enemy-half squares reached

Example:

json {   "piece": "bishop",   "square": "c1",   "mobility_count": 1,   "reachable_squares": ["d2"],   "blocked_by": ["d2_white_pawn"] } 

## 15.1 Side-Level Mobility

Aggregate:

text sum of piece mobility 

Be careful not to present this as exact positional evaluation.

## 15.2 Safe Mobility

Later enhancement:

Count only destination squares not controlled by lower-value enemy pieces.

This is more complicated and should not be in the first version.

---

# 16. Piece Activity Features

Activity is not the same as mobility.

Useful facts include:

- rook on open file
- rook on seventh rank
- knight in enemy territory
- bishop controlling long diagonal
- piece attacking enemy king zone
- piece attacking a weakness
- trapped or nearly trapped piece
- queen exposed to tempo attack

## 16.1 Low-Mobility Candidate

Initial rule:

text mobility count <= 1 

This creates a candidate, not a final trapped-piece claim.

## 16.2 Trapped Piece Candidate

Possible initial conditions:

- mobility <= 1
- piece is attacked
- no safe legal retreat
- piece is not intentionally immobile, such as a blocked rook in opening

Engine verification should be required before claiming a piece is lost.

---

# 17. Center Features

Use central squares:

text d4, e4, d5, e5 

For each square return:

- white attackers
- black attackers
- occupying piece
- pawn control
- total control difference

Example:

json {   "d4": {     "occupied_by": "white_pawn",     "white_attackers": ["c2_pawn", "f3_knight"],     "black_attackers": ["f5_knight"]   } } 

Also return extended center later:

text c3, d3, e3, f3 c4, d4, e4, f4 c5, d5, e5, f5 c6, d6, e6, f6 

---

# 18. Space Features

Space should initially be represented by raw counts.

For White:

- controlled squares on ranks 5 through 8
- advanced pawn squares
- occupied squares in enemy half

For Black:

- controlled squares on ranks 1 through 4
- advanced pawn squares
- occupied squares in enemy half

Return:

json {   "white": {     "controlled_enemy_half_squares": [],     "advanced_pawns": []   },   "black": {} } 

Avoid immediately converting this to a score.

---

# 19. Forcing Move Features

For the side being evaluated, count legal:

- checks
- captures
- promotions
- checkmates

Return actual moves.

json {   "checks": ["Qh7+", "Bxf7+"],   "captures": ["Nxe5", "Bxf7+"],   "promotions": [],   "checkmates": [] } 

## 19.1 Threat Candidates

Initial threat candidates:

- attack on queen
- attack on undefended rook
- attack on undefended minor piece
- mate threat confirmed by shallow engine search
- promotion threat

Threat candidates should not automatically be treated as forced.

---

# 20. Initiative Signals

Do not calculate a final initiative score yet.

Return:

- legal checks
- legal captures
- attacks on queen
- attacks on loose pieces
- number of forcing moves
- king-zone attackers
- MultiPV reply spread when engine data is available
- only-move situations when engine data is available

Example:

json {   "white": {     "checks": 2,     "captures": 5,     "queen_attacks": 1,     "loose_piece_attacks": 2,     "king_zone_attackers": 3   } } 

Interpretation belongs in a later layer.

---

# 21. Coordination Features

Extract:

- defended pieces
- undefended pieces
- connected rooks
- queen-rook battery
- queen-bishop battery
- two rooks doubled
- multiple attackers on same target
- multiple defenders of same key square
- pieces jointly attacking king zone

## 21.1 Batteries

Detect simple line-piece batteries:

- queen behind bishop on same diagonal
- queen behind rook on same rank or file
- rook behind rook on same rank or file
- bishop pair targeting same diagonal region

Return geometry and target.

## 21.2 Shared Target Pressure

For every enemy piece or pawn:

- attackers
- defenders
- attacker count
- defender count
- net numerical pressure

Do not automatically claim the target is tactically lost.

---

# 22. Tactical Basics

This feature group should reuse existing motif detection where available.

Include:

- check
- double check
- absolute pin
- discovered check candidate
- fork candidate
- skewer candidate
- hanging piece
- mate threat
- promotion threat

Use existing tactical motif API for verified motifs.

The feature extractor may return geometric candidates separately.

Example:

json {   "verified_motifs": ["pin"],   "candidate_motifs": ["discovered_attack"] } 

Do not mix verified and candidate motifs.

---

# 23. Structure Tags

The raw feature extractor should not own all structural classification logic.

Recommended split:

text raw pawn features → structure classifier → contextual structure tags 

Example:

text isolated white pawn on d4 

May become:

text iqp_structure 

in a middlegame with pieces and queens.

Or:

text isolated_pawn_endgame_weakness 

in a simplified endgame.

Structure tags should include:

- tag
- side
- confidence
- evidence
- applicable phase

---

# 24. History-Dependent vs Position-Only Features

## Position-Only

Can be derived from FEN:

- material
- pawn structure
- attacks
- defenders
- king zone
- open files
- mobility
- current checks
- castling rights
- current piece placement

## History-Dependent

Require PGN or move history:

- same piece moved multiple times
- queen moved early
- when castling occurred
- whether castling rights were lost by movement
- repetition
- exact opening path
- time spent in a structure
- move-order-specific development loss

These two classes should remain clearly separated in the output.

---

# 25. Feature Evidence Format

Every nontrivial feature should use:

json {   "id": "rook_on_open_file",   "side": "white",   "value": true,   "evidence": [     {       "rook_square": "c1",       "file": "c",       "white_pawns_on_file": [],       "black_pawns_on_file": []     }   ] } 

This makes debugging and future explanations easier.

---

# 26. Versioning

Every feature result should include:

json {   "feature_extractor_version": "1.0.0" } 

Later rule changes must update the version.

This is necessary because:

- stored features may become stale
- annotations depend on exact feature logic
- evaluation comparisons require reproducibility

---

# 27. Caching

Cache FEN-only features using:

text normalized FEN + feature extractor version 

Do not include halfmove and fullmove counters in the cache key unless the feature depends on them.

History-dependent features should use:

text game position id + move history hash + extractor version 

---

# 28. Testing Strategy

## 28.1 Unit Tests

Test each helper independently.

Examples:

- isolated pawn detection
- doubled pawn detection
- passed pawn detection
- pawn island grouping
- open file detection
- king zone on corner squares
- attackers and defenders
- pinned piece detection
- connected rooks
- legal checks
- mobility counts

## 28.2 Golden Positions

Create manually reviewed FENs for:

- exposed king
- intact castled king
- open file near king
- hanging queen
- loose bishop
- isolated queen pawn
- hanging pawns
- passed pawn
- rook on open file
- connected rooks
- trapped knight
- bishop pair
- opposite-colored bishops
- space advantage
- central king
- closed center

Expected output should be stored as fixtures.

## 28.3 Regression Tests

When rules change:

- rerun all golden positions
- compare previous and new outputs
- review intentional differences

---

# 29. Implementation Order

Implement in this order.

## Phase 1

- basic board state
- material
- pawn features
- open and semi-open files
- attackers and defenders
- undefended and hanging pieces
- pinned pieces

## Phase 2

- king zone
- pawn cover
- open files near king
- king-zone attackers and defenders
- legal checks

## Phase 3

- piece-level mobility
- rook activity
- low-mobility candidates
- center control

## Phase 4

- forcing moves
- queen attacks
- loose-piece attacks
- initiative signals

## Phase 5

- development from move history
- connected rooks
- batteries
- shared target pressure

## Phase 6

- contextual structure tags
- game phase gating
- endgame weakness labels

---

# 30. First Production Scope

The first stable version should return:

text basic board state material piece counts piece attackers and defenders undefended pieces hanging pieces pinned pieces pawn squares isolated pawns doubled pawns passed pawns pawn islands pawn chains pawn majorities open files semi-open files rook file activity king location king zone king-zone attacks pawn cover center control legal checks 

Do not block release waiting for:

- initiative score
- king safety score
- coordination score
- weak-square detection
- backward pawns
- outposts
- bad bishop detection
- compensation evaluation

Those should come after the core raw facts are trusted.

---

# 31. Final Output Example

json {   "fen": "...",   "feature_extractor_version": "1.0.0",   "side_to_move": "white",   "game_phase": {     "phase": "middlegame",     "evidence": [       "both queens remain",       "four minor pieces remain",       "fullmove number is 18"     ]   },   "material": {     "white_score_cp": 3770,     "black_score_cp": 3670,     "difference_cp_white_perspective": 100,     "bishop_pair": {       "white": true,       "black": false     }   },   "piece_safety": {     "white_undefended": ["e4"],     "black_undefended": ["c6"],     "white_hanging": [],     "black_hanging": ["c6"],     "details": []   },   "pawn_structure": {     "white_pawns": [],     "black_pawns": [],     "isolated": {       "white": ["d4"],       "black": []     },     "doubled": {       "white": [],       "black": []     },     "passed": {       "white": [],       "black": []     },     "pawn_islands": {       "white_count": 3,       "black_count": 2     },     "majorities": {       "queenside": "white",       "kingside": "black"     }   },   "files": {     "open": ["c"],     "white_semi_open": ["e"],     "black_semi_open": ["f"]   },   "king_safety": {     "white": {       "king_square": "g1",       "castled": "kingside",       "king_zone": ["f1", "g1", "h1", "f2", "g2", "h2"],       "attacked_zone_squares": ["h2"],       "enemy_attackers": ["h4_queen"],       "pawn_cover": {         "expected": ["f2", "g2", "h2"],         "present": ["f2", "g2"],         "missing": ["h2"]       },       "open_files_near_king": [],       "semi_open_files_near_king": ["h"]     }   },   "rook_activity": {     "white_rooks_on_open_files": ["c1"],     "black_rooks_on_open_files": []   },   "center": {     "d4": {       "white_attackers": 2,       "black_attackers": 1     },     "e4": {       "white_attackers": 1,       "black_attackers": 2     }   },   "forcing_moves": {     "white": {       "checks": ["Qh7+"],       "captures": ["Nxe5"],       "promotions": []     }   } } 

# 32. Final Rule

The feature extractor should describe the board accurately enough that another system can later say:

> This move weakened your king because it removed the h-pawn, opened the h-file, and allowed the opponent’s queen to attack two king-zone squares.

The feature extractor itself should only return:

text h-pawn missing h-file semi-open queen attacks king zone 

Interpretation belongs in the next layer.