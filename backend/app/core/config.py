from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    DATABASE_URL: str
    STOCKFISH_PATH: str = ""
    # Long-lived Stockfish processes (one per concurrent game when sized equally).
    STOCKFISH_POOL_SIZE: int = 8
    # UCI Threads per engine (1 = single-core instance; scale out via pool size).
    STOCKFISH_THREADS: int = 1
    # Position-level parallelism within one game (1 when pool backs concurrent games).
    STOCKFISH_POSITION_MAX_PARALLEL: int = 1
    # Full game pipelines (Stockfish + tags + motifs) running concurrently.
    GAME_PROCESSING_MAX_PARALLEL: int = 8
    ANALYSIS_DEPTH: int = 12
    # Engine-driven tactical verification (multipv analysis)
    TACTICAL_ENGINE_DEPTH: int = 15
    TACTICAL_MULTIPV: int = 3
    TACTICAL_PV_MAX_PLIES: int = 4
    TACTICAL_CONFIDENCE_THRESHOLD: float = 0.55
    # Tactical motifs (ChessGrammar API only — https://chessgrammar.com/docs/api-reference)
    CHESSGRAMMAR_BASE_URL: str = "https://chessgrammar.com/api/v1"
    CHESSGRAMMAR_API_KEY: str | None = None  # Bearer cg_… for paid tier (api.chessgrammar.com)
    CHESSGRAMMAR_DEPTH: str = "l2"  # l1 = fast scan; l2 = forcing-tree confirmation
    CHESSGRAMMAR_MIN_CONFIDENCE: float = 0.42
    CHESSGRAMMAR_WITH_SEQUENCE: bool = False
    CHESSGRAMMAR_PATTERNS: str = ""  # comma-separated filter; empty = all 10 patterns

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
    OPENING_ENRICH_GAME_DETAIL: bool = True
    AUTO_ANALYZE_ON_IMPORT: bool = True

    class Config:
        env_file = ".env"


settings = Settings()
