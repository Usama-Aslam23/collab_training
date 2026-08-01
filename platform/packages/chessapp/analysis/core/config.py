import os
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# .../platform/packages/chessapp/analysis/core/config.py → platform root is parents[4]
_PLATFORM_ROOT = Path(__file__).resolve().parents[4]
_DEFAULT_DB = f"sqlite:///{_PLATFORM_ROOT / 'data' / 'platform.db'}"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(_PLATFORM_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    DATABASE_URL: str = _DEFAULT_DB
    STOCKFISH_PATH: str = ""
    # Long-lived Stockfish processes (one per concurrent game when sized equally).
    STOCKFISH_POOL_SIZE: int = 8
    # UCI Threads per engine (1 = single-core instance; scale out via pool size).
    STOCKFISH_THREADS: int = 1
    # Position-level parallelism within one game (1 when pool backs concurrent games).
    STOCKFISH_POSITION_MAX_PARALLEL: int = 1
    # Full game pipelines (Stockfish + tags + motifs) running concurrently.
    GAME_PROCESSING_MAX_PARALLEL: int = 8
    # Per-position analysis timeout (seconds) to avoid wedged engine calls.
    STOCKFISH_ANALYZE_TIMEOUT_SECONDS: float = 6.0
    ANALYSIS_DEPTH: int = 12
    # Move quality: within this many cp of engine best → tag as "best" (~0.1 pawn).
    BEST_MOVE_TOLERANCE_CP: int = 10
    # When already ±DECIDED_ADVANTAGE_CP up, scale down cp loss for tagging/accuracy.
    DECIDED_ADVANTAGE_CP: int = 500
    DECIDED_DAMPEN_RANGE_CP: int = 800
    DECIDED_MIN_SCALE: float = 0.15
    # Engine-driven tactical verification (multipv analysis)
    TACTICAL_ENGINE_DEPTH: int = 15
    TACTICAL_MULTIPV: int = 3
    TACTICAL_PV_MAX_PLIES: int = 4
    TACTICAL_CONFIDENCE_THRESHOLD: float = 0.55
    # Tactical motifs (ChessGrammar API only — https://chessgrammar.com/docs/api-reference)
    CHESSGRAMMAR_BASE_URL: str = "https://chessgrammar.com/api/v1"
    CHESSGRAMMAR_API_KEY: str | None = None  # Bearer cg_… for paid tier (api.chessgrammar.com)
    CHESSGRAMMAR_DEPTH: str = "l2"  # l1 = fast scan; l2 = forcing-tree confirmation
    CHESSGRAMMAR_MIN_CONFIDENCE: float = 0.75
    CHESSGRAMMAR_WITH_SEQUENCE: bool = True
    CHESSGRAMMAR_PATTERNS: str = ""  # comma-separated filter; empty = all 10 patterns
    # If true, motif extraction is queued (rate-limited worker) instead of inline calls.
    CHESSGRAMMAR_QUEUE_ENABLED: bool = True
    # Requests per second for the queue worker (keep low for free tier).
    CHESSGRAMMAR_QUEUE_RPS: float = 0.5
    # Max retry attempts before marking a task failed.
    CHESSGRAMMAR_QUEUE_MAX_RETRIES: int = 6

    def chessgrammar_patterns(self) -> list[str] | None:
        raw = (self.CHESSGRAMMAR_PATTERNS or "").strip()
        if not raw:
            return None
        return [p.strip() for p in raw.split(",") if p.strip()]

    # External platforms (game import)
    LICHESS_API_BASE_URL: str = "https://lichess.org"
    CHESSCOM_API_BASE_URL: str = "https://api.chess.com"
    EXTERNAL_API_TIMEOUT_SECONDS: float = 45.0
    # Lichess Opening Explorer + game export (optional personal API token)
    LICHESS_TOKEN: str | None = None
    OPENING_EXPLORER_BASE_URL: str = "https://explorer.lichess.org"
    OPENING_CACHE_TTL_SECONDS: int = 86_400  # 24h
    OPENING_MAX_PLY_NUMBER: int = 24  # half-move index: enrich plies 0..23 (~12 full moves)
    OPENING_LICHESS_SPEEDS: str = "blitz,rapid,classical,correspondence"
    OPENING_LICHESS_RATINGS: str = "0,1600,2000,2200,2500"
    OPENING_API_TIMEOUT_SECONDS: float = 12.0
    OPENING_API_RETRIES: int = 3
    OPENING_API_CONCURRENCY: int = 2
    # When True, bulk-attaches Lichess explorer data to every game position on GET /games/{id}.
    # The UI normally loads book stats per FEN while viewing instead.
    OPENING_ENRICH_GAME_DETAIL: bool = False
    # During Stockfish analysis, fetch Lichess book stats only until the game leaves book
    # (for opening name / book-exit insights). Not per-move bulk enrichment.
    OPENING_ENRICH_INSIGHTS: bool = True
    STRUCTURE_ENRICH_GAME_DETAIL: bool = True
    AUTO_ANALYZE_ON_IMPORT: bool = True


settings = Settings()
