from datetime import date, datetime

from pydantic import BaseModel, Field, field_validator


class ArrowAnnotation(BaseModel):
    from_square: str = Field(alias="from")
    to: str
    color: str = "green"

    model_config = {"populate_by_name": True}


class LineStep(BaseModel):
    moves: list[str]
    comment: str = ""
    arrows: list[dict[str, str]] = Field(default_factory=list)
    """FEN before this step's move(s) — computed when line/tree is served."""
    fen: str | None = None


class LineSummary(BaseModel):
    id: str
    name: str
    move_count: int
    sort_order: int
    chapter: str = ""
    default_learn_depth: int | None = None


class CourseSummary(BaseModel):
    id: str
    title: str
    description: str = ""
    side: str = "white"
    tags: list[str] = []
    difficulty: str = "intermediate"
    line_count: int = 0
    total_moves: int = 0


class CourseDetail(BaseModel):
    id: str
    title: str
    description: str = ""
    side: str = "white"
    tags: list[str] = []
    difficulty: str = "intermediate"
    lines: list[LineSummary] = []


class LineDetail(BaseModel):
    id: str
    course_id: str
    name: str
    moves_san: list[str]
    steps: list[LineStep] = []
    starting_fen: str | None = None
    notes: str = ""
    chapter: str = ""
    default_learn_depth: int | None = None
    course_title: str = ""
    course_side: str = "white"


class OpeningStateRequest(BaseModel):
    line_id: str
    played_san: list[str] = Field(default_factory=list)
    mode: str = "learn"
    start_at_index: int | None = None
    max_plies: int | None = None


class OpeningStateResponse(BaseModel):
    valid: bool
    fen: str | None = None
    finished: bool = False
    user_to_move: bool = False
    opponent_move_san: str | None = None
    expected_move_san: str | None = None
    acceptable_moves: list[str] | None = None
    move_index: int = 0
    step_index: int = 0
    comment: str | None = None
    arrows: list[dict[str, str]] = Field(default_factory=list)
    branch_options: list[str] | None = None
    error: str | None = None


class PrepTreeEdge(BaseModel):
    san: str
    comment: str = ""
    arrows: list[dict[str, str]] = Field(default_factory=list)
    """FEN after this move from the parent position."""
    fen: str | None = None
    children: list["PrepTreeEdge"] = Field(default_factory=list)


class PrepTreeRoot(BaseModel):
    comment: str = ""
    arrows: list[dict[str, str]] = Field(default_factory=list)
    """FEN at the root (before any booked move in this tree)."""
    fen: str | None = None
    children: list[PrepTreeEdge] = Field(default_factory=list)


PrepTreeEdge.model_rebuild()


class TryMoveRequest(BaseModel):
    fen: str
    move_san: str | None = None
    move_uci: str | None = None


class TryMoveResponse(BaseModel):
    legal: bool
    fen_after: str | None = None
    san_played: str | None = None
    error: str | None = None


class ProgressRecord(BaseModel):
    line_id: str
    line_name: str
    course_id: str
    course_title: str
    mastery: float
    times_completed: int
    times_failed: int
    current_streak: int
    next_review_at: datetime | None = None
    last_studied_at: datetime | None = None


class ProgressUpdate(BaseModel):
    client_id: str
    line_id: str
    completed: bool = False
    failed: bool = False
    step_index: int | None = None
    step_correct: bool | None = None


class MoveWeakness(BaseModel):
    line_id: str
    line_name: str
    course_id: str
    course_title: str
    step_index: int
    mastery: float
    times_failed: int
    next_review_at: datetime | None = None


class ReviewItem(BaseModel):
    line_id: str
    line_name: str
    course_id: str
    course_title: str
    mastery: float
    next_review_at: datetime | None = None
    weak_step_index: int | None = None


class StatsResponse(BaseModel):
    client_id: str
    courses_started: int
    lines_studied: int
    total_completions: int
    average_mastery: float
    due_for_review: int
    weak_moves_due: int = 0


class DayActivity(BaseModel):
    date: str
    plies: int
    lines_completed: int


class DashboardStatsResponse(BaseModel):
    daily_goal_plies: int
    today_plies: int
    goal_met: bool
    goal_progress_pct: int
    current_streak_days: int
    week: list[DayActivity]


class StudySettingsUpdate(BaseModel):
    daily_goal_plies: int = Field(ge=1, le=500)


class ProfileRegisterRequest(BaseModel):
    display_name: str
    client_id: str


class ProfileLoginRequest(BaseModel):
    token: str
    client_id: str


class ExternalProfileResponse(BaseModel):
    provider: str
    username: str
    provider_user_id: str | None
    title: str | None
    rating: int | None
    profile_url: str


class PlatformAccountCreate(BaseModel):
    provider: str
    username: str


class PlatformAccountResponse(BaseModel):
    id: int
    client_id: str
    provider: str
    provider_username: str
    provider_user_id: str | None
    profile_url: str | None
    is_active: bool
    last_synced_at: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}


class PlatformAccountListResponse(BaseModel):
    accounts: list[PlatformAccountResponse]


class SyncGamesRequest(BaseModel):
    max_games: int = Field(default=20, ge=1, le=500)
    time_classes: list[str] = Field(
        default_factory=lambda: ["blitz", "rapid", "daily"],
        description="bullet, blitz, rapid, daily",
    )
    since_date: date | None = None
    until_date: date | None = None
    incremental: bool = False
    analyze_after_sync: bool = True

    @field_validator("time_classes")
    @classmethod
    def _non_empty_time_classes(cls, v: list[str]) -> list[str]:
        if not v:
            raise ValueError("Select at least one time class")
        return v


class SyncGamesResponse(BaseModel):
    account_id: int
    fetched: int
    imported: int
    cached: int
    refreshed: int = 0
    failed: int


class ImportedGameSummary(BaseModel):
    id: int
    source: str
    source_game_id: str
    white_player: str
    black_player: str
    result: str
    opening_name: str | None
    time_class: str | None
    time_control: str | None
    played_at: datetime | None
    analysis_run_id: int | None = None
    analysis_complete: bool = False
    cached_at: datetime | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class GameStockfishAnalysisResponse(BaseModel):
    status: str
    analysis_run_id: int | None = None
    analysis_job_id: int | None = None
    detail: dict | None = None
    message: str | None = None


class AnalyzeBatchRequest(BaseModel):
    game_ids: list[int] | None = None
    limit: int = Field(20, ge=1, le=500)
    rerun: bool = False
    only_unanalyzed: bool = True


class AnalyzeBatchResponse(BaseModel):
    status: str
    queued: int
    message: str
    job_id: int | None = None


class AnalyzeBatchStatusResponse(BaseModel):
    status: str
    total: int
    completed: int
    failed: int
    current_game_ids: list[int] = []
    current_run_ids: list[int] = []
    errors: list[dict[str, str | int]] = []


class ImportedGameDetail(ImportedGameSummary):
    raw_pgn: str
    provider_username: str | None = None
    intelligence_snapshot: dict | None = None


class ImportedGameListResponse(BaseModel):
    games: list[ImportedGameSummary]


class ProfileResponse(BaseModel):
    id: str
    user_id: int | None = None
    display_name: str
    token: str
    primary_client_id: str


class OpeningGapItem(BaseModel):
    ply: int
    move_number: int
    played_san: str
    book_moves: list[str]
    reason: str
    course_id: str | None = None
    line_id: str | None = None
    line_name: str | None = None
    course_title: str | None = None


class MatchedLineSummary(BaseModel):
    course_id: str
    course_title: str
    line_id: str
    line_name: str
    plies_matched: int


class OpeningGapAnalysisResponse(BaseModel):
    moves_played: int
    final_fen: str | None
    first_gap_ply: int | None
    gaps: list[OpeningGapItem]
    matched_line: MatchedLineSummary | None = None
    in_book_throughout: bool = False


class AnalyzePgnRequest(BaseModel):
    pgn: str
    user_side: str
    course_id: str | None = None
    max_plies: int = Field(default=50, ge=4, le=120)


class StudyQueueItem(BaseModel):
    id: str
    kind: str
    priority: int
    title: str
    subtitle: str
    href: str
    action_label: str


class IntelligenceReportResponse(BaseModel):
    generated_at: str
    games_analyzed: int
    games_with_snapshot: int
    pending_snapshot: int
    mistake_totals: dict[str, int]
    top_motifs: list[dict[str, int | str]]
    top_openings: list[dict[str, int | str]]
    early_book_exit_games: int
    insights: list[str]
    study_queue: list[StudyQueueItem]


class IntelligenceRebuildResponse(BaseModel):
    status: str
    rebuilt: int
    failed: int
    message: str


# Admin
class AdminCourseCreate(BaseModel):
    id: str | None = None
    title: str
    description: str = ""
    side: str = "white"
    tags: list[str] = Field(default_factory=list)
    difficulty: str = "intermediate"
    published: bool = True


class AdminCourseUpdate(BaseModel):
    title: str | None = None
    description: str | None = None
    side: str | None = None
    tags: list[str] | None = None
    difficulty: str | None = None
    published: bool | None = None


class AdminLineCreate(BaseModel):
    id: str | None = None
    course_id: str
    name: str
    moves_san: list[str] = Field(default_factory=list)
    steps: list[LineStep] | None = None
    starting_fen: str | None = None
    notes: str = ""
    sort_order: int = 0
    chapter: str = ""
    default_learn_depth: int | None = None


class AdminLineUpdate(BaseModel):
    name: str | None = None
    moves_san: list[str] | None = None
    steps: list[LineStep] | None = None
    starting_fen: str | None = None
    notes: str | None = None
    sort_order: int | None = None
    chapter: str | None = None
    default_learn_depth: int | None = None


class PgnImportRequest(BaseModel):
    pgn: str
    name: str = "Imported line"


class PgnImportResponse(BaseModel):
    moves_san: list[str]
    steps: list[LineStep]
    move_count: int


class ValidateMovesRequest(BaseModel):
    moves_san: list[str] | None = None
    steps: list[LineStep] | None = None
    starting_fen: str | None = None


class ValidateMovesResponse(BaseModel):
    valid: bool
    error: str | None = None


# --- Chess prep (user repertoire lines) ---


class PrepLineSummary(BaseModel):
    id: str
    name: str
    side: str = "white"
    move_count: int = 0
    branch_count: int = 0
    tags: list[str] = Field(default_factory=list)
    mastery: float = 0.0
    updated_at: datetime | None = None


class PrepProgressRecord(BaseModel):
    prep_line_id: str
    mastery: float = 0.0
    times_completed: int = 0
    times_failed: int = 0
    current_streak: int = 0
    next_review_at: datetime | None = None
    last_studied_at: datetime | None = None


class PrepLineDetail(BaseModel):
    id: str
    name: str
    side: str = "white"
    moves_san: list[str] = Field(default_factory=list)
    steps: list[LineStep] = Field(default_factory=list)
    tree: PrepTreeRoot | None = None
    starting_fen: str | None = None
    notes: str = ""
    tags: list[str] = Field(default_factory=list)
    created_at: datetime | None = None
    updated_at: datetime | None = None
    progress: PrepProgressRecord | None = None


class PrepLineCreate(BaseModel):
    client_id: str
    name: str
    side: str = "white"
    tree: PrepTreeRoot | None = None
    steps: list[LineStep] | None = None
    moves_san: list[str] | None = None
    starting_fen: str | None = None
    notes: str = ""
    tags: list[str] = Field(default_factory=list)

    @field_validator("side")
    @classmethod
    def _side(cls, v: str) -> str:
        s = v.lower().strip()
        if s not in ("white", "black"):
            raise ValueError("side must be white or black")
        return s


class PrepLineUpdate(BaseModel):
    client_id: str
    name: str | None = None
    side: str | None = None
    tree: PrepTreeRoot | None = None
    steps: list[LineStep] | None = None
    moves_san: list[str] | None = None
    starting_fen: str | None = None
    notes: str | None = None
    tags: list[str] | None = None


class PrepPgnImportRequest(BaseModel):
    client_id: str
    pgn: str
    name: str = "Imported prep line"
    side: str = "white"
    notes: str = ""
    tags: list[str] = Field(default_factory=list)


class PrepPgnImportResponse(BaseModel):
    line: PrepLineDetail


class PrepOpeningStateRequest(BaseModel):
    client_id: str
    played_san: list[str] = Field(default_factory=list)
    mode: str = "learn"
    start_at_index: int | None = None
    max_plies: int | None = None
    """How to pick opponent moves when multiple branches exist: first (main line) or random."""
    opponent_pick: str = "first"
    """When set, train this exact line (opponent moves forced). played_san must stay on this path."""
    target_path: list[str] | None = None


class PrepVariationSummary(BaseModel):
    path: list[str]
    label: str
    start_path: list[str]
    is_main: bool


class PrepProgressUpdate(BaseModel):
    client_id: str
    prep_line_id: str
    completed: bool = False
    failed: bool = False
    step_index: int | None = None
    step_correct: bool | None = None
