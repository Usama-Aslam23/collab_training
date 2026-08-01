Chessapp Product Strategy & Architecture

1. Product Identity

Chessapp is not just a chess analysis tool.

The long-term vision is a conversational chess improvement platform that combines:

* Opening training
* Game analysis
* Tactical motif detection
* Personalized weakness tracking
* Opening knowledge retrieval
* AI-assisted coaching
* Chat-driven workflows through MCP tools

The system should help users answer:

* What openings am I weakest in?
* What mistakes do I repeat?
* What should I study next?
* Why do I struggle in certain structures?
* How do stronger players handle these positions?

The platform should evolve from:

“analyze this game”

to:

“understand me as a player and guide improvement over time”

⸻

2. Current Architecture

Main Products

Opening Trainer

Primary product and UI.

Responsibilities:

* Repertoire study
* SRS reviews
* Gap detection
* Game sync
* Dashboard
* Future training workflows

Tech:

* Next.js frontend
* FastAPI backend
* SQLite/Postgres

Chessapp Analyzer

Dedicated chess analysis engine.

Responsibilities:

* PGN import
* Stockfish analysis
* Position storage
* Tactical motifs
* Opening explorer integration
* Move quality classification

Tech:

* FastAPI
* Postgres
* Stockfish

⸻

3. Strategic Product Direction

The future product direction is:

Chat-Driven Chess Improvement

Users should be able to interact with their chess history conversationally.

Examples:

* Analyze my last 20 games for opening weaknesses.
* What tactical motifs do I miss most often?
* Why do I struggle against the Sicilian?
* Show me my worst endgames this month.
* Build a study plan from my recent losses.
* Compare my win rates by opening.

This requires:

* Internal APIs
* MCP tools
* Structured chess data
* Opening knowledge retrieval
* Long-term user memory

⸻

4. High-Level System Vision

User Chat
→ LLM Agent
→ MCP Tool Calls
→ Internal Chess APIs
→ Databases / Stockfish / Opening DB / RAG
→ Structured Results
→ Personalized Response

The LLM should not directly analyze raw PGNs.

Instead:

* chess logic comes from backend systems
* the LLM orchestrates tools and explains findings

⸻

5. Core System Layers

Layer 1 — Chess Backend (Source of Truth)

This layer owns:

* games
* positions
* engine evaluations
* motifs
* openings
* reports
* user statistics
* training data

This layer must remain deterministic and structured.

The backend should decide:

* whether a move is good or bad
* whether a tactic exists
* where the opening ended
* what motifs were present

The LLM should never replace this logic.

⸻

Layer 2 — Tool/API Layer

This layer exposes structured operations.

Examples:

* get_recent_games
* analyze_game
* analyze_games
* get_opening_weaknesses
* get_tactical_weaknesses
* get_training_report
* get_opening_context
* get_endgame_statistics
* get_recurring_blunders

These tools should return structured JSON.

The chat system will consume these tools.

⸻

Layer 3 — MCP Server

Purpose:
Expose internal chess APIs to AI agents.

Important:
The MCP server should not contain chess logic.

It should:

* validate requests
* call internal APIs
* return structured responses

The MCP layer is orchestration only.

⸻

Layer 4 — Conversational Layer

This is the user-facing AI interface.

Responsibilities:

* natural language interaction
* explanation
* summarization
* coaching tone
* study guidance

The conversational layer combines:

* structured analysis
* opening RAG context
* historical player patterns

⸻

6. Opening Intelligence System

This is a major strategic area.

The platform should deeply understand:

* openings
* variations
* sidelines
* transpositions
* structures
* opening plans

⸻

7. Opening Classification Strategy

Core Rule

Openings should be classified by POSITION, not move order.

Reason:
Many openings transpose.

Example:

1.d4 d5 2.c4 e6

and

1.c4 e6 2.d4 d5

can reach the same structure.

Therefore:

* move sequence alone is insufficient
* position matching is required

⸻

Position Matching Strategy

For each analyzed position:

1. Generate normalized fen_key
2. Search opening database
3. Collect all matching openings
4. Continue through game
5. Select deepest valid match

Deepest match usually represents:

* most specific variation
* most accurate classification

Example:

Queen's Pawn Game
→ Queen's Gambit
→ Queen's Gambit Declined
→ Orthodox Defense

The final label should be the deepest reliable match.

⸻

8. Opening Database Design

The opening database should contain:

* ECO code
* opening name
* variation name
* move sequence
* fen_key
* ply depth

Example:

{
  "eco": "D50",
  "opening": "Queen's Gambit Declined",
  "variation": "Orthodox Defense",
  "moves": "1.d4 d5 2.c4 e6 3.Nc3 Nf6",
  "fen_key": "...",
  "ply": 8
}

Important:
fen_key is the primary matching field.

⸻

9. Opening Sources

Static Opening Data

Use:

* Lichess chess-openings dataset
* ECO datasets

Purpose:

* names
* ECO codes
* variation names
* canonical lines

⸻

Opening Explorer Data

Use:

* Lichess Opening Explorer API

Purpose:

* move popularity
* win rates
* top continuations
* sideline detection
* practical statistics

⸻

Future Opening Tree

Long-term:
Build internal opening tree from Lichess PGN databases.

Purpose:

* remove external dependency
* faster queries
* deeper statistics
* custom analytics

⸻

10. Opening Service

The opening system should exist as a dedicated service layer.

Responsibilities:

* opening identification
* variation detection
* transposition handling
* opening explorer queries
* book exit detection
* sideline classification

⸻

Opening Service Flow

Position Request
→ Cache Lookup
→ Opening DB Match
→ Lichess Explorer Fallback
→ Normalize Results
→ Return Structured Opening Data

⸻

11. Book Exit Detection

Goal:
Identify where a player leaves known theory.

Strategy:

After opening classification:

1. Query opening explorer for next moves
2. Compare played move to known moves
3. Detect:
    * rare move
    * sideline
    * unknown move

Classification example:

* Mainline: >25% popularity
* Common: 5–25%
* Sideline: 1–5%
* Rare: <1%
* Unknown: not found

⸻

12. Tactical Motif System

Current motifs:

* fork
* pin
* skewer
* hangingPiece
* sacrifice
* discoveredAttack
* deflection
* attraction
* interference
* xRayAttack
* etc.

⸻

Strategic Direction

Motifs should not rely solely on ML confidence.

Motifs should be VERIFIED using:

* Stockfish PV lines
* evaluation swings
* tactical continuations

The system should:

1. detect candidate motifs
2. compare against engine lines
3. verify tactical validity
4. assign confidence

This creates stronger and more trustworthy tactical labeling.

⸻

13. Training & Improvement System

This is the core long-term value.

The system should aggregate patterns across many games.

Examples:

* recurring opening issues
* repeated tactical mistakes
* weak pawn structures
* endgame weaknesses
* time-pressure blunders

⸻

Desired Output

Example:

Across your last 20 games:
- 41% of major mistakes involved hanging pieces
- You leave book early in Sicilian positions
- Your conversion rate drops significantly in rook endgames
- Knight forks are your most missed tactical motif

This is the core differentiator.

⸻

14. Game-Driven Training Loop

Target workflow:

Sync Games
→ Analyze Games
→ Detect Weaknesses
→ Create Study Tasks
→ Train Weak Areas
→ Measure Improvement

The platform should continuously turn gameplay into personalized training.

⸻

15. RAG System for Opening Knowledge

The RAG system should provide:

* opening explanations
* strategic ideas
* common plans
* pawn structures
* traps
* middlegame themes
* model game notes
* common mistakes

Important:
The RAG system should NOT determine:

* move quality
* tactical correctness
* engine evaluations

That remains backend logic.

RAG exists only for explanatory context.

⸻

16. RAG Architecture

Inputs

* opening name
* ECO
* variation
* user question

Retrieval

Retrieve relevant opening chunks.

Output

Provide contextual explanation.

Example:

In the Exchange QGD, White often plays for a minority attack with b4-b5.
Black usually seeks active counterplay with ...c5.

⸻

17. Recommended Data Sources

Openings

* Lichess chess-openings
* ECO datasets
* Lichess Opening Explorer API

Games

* Lichess API
* Chess.com archives
* Lichess PGN database

Opening Explanations

Initially:

* manually curated notes
* permissive/public content
* internally generated summaries

Avoid:

* copyrighted opening books
* aggressive scraping

⸻

18. Immediate Strategic Priorities

Do NOT focus on:

* RL training
* custom LLM training
* massive neural architectures
* over-engineering ML

The priority is:

* structured chess understanding
* useful training outputs
* conversational workflows
* player memory

⸻

19. Current Product Strengths

Already implemented:

* PGN import
* Stockfish integration
* Opening trainer
* SRS system
* Game sync
* Opening gap analysis
* Tactical motif system
* Batch analysis
* Lichess explorer integration
* Interactive analysis UI

This is already a strong foundation.

⸻

20. Most Important Missing Piece

The missing link is:

Unified Improvement Intelligence

The system currently analyzes games.

It does not yet fully:

* aggregate weaknesses
* generate longitudinal insights
* create adaptive training plans
* connect analysis directly to study workflows

That is the next major milestone.

⸻

21. Immediate Next Product Milestone

Build:

Unified Game Intelligence Pipeline

Goal:
Turn analyzed games into structured training recommendations.

Pipeline:

Games
→ Opening Classification
→ Tactical Classification
→ Weakness Aggregation
→ Training Recommendation
→ Study Queue

This milestone should become the center of the product.

⸻

22. Long-Term Vision

Long-term Chessapp becomes:

* opening trainer
* analysis engine
* chess memory system
* personalized coach
* conversational chess assistant
* adaptive study platform

The product should feel like:

An AI chess coach that deeply understands your games, patterns, openings, and recurring weaknesses.

Not:

A UI wrapper around Stockfish.