import json
from datetime import date, datetime, timezone

from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from chessapp.shared.database import Base
from chessapp.shared.models.user import User


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Course(Base):
    __tablename__ = "courses"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    title: Mapped[str] = mapped_column(String(256))
    description: Mapped[str] = mapped_column(Text, default="")
    side: Mapped[str] = mapped_column(String(16), default="white")
    tags: Mapped[str] = mapped_column(Text, default="[]")
    difficulty: Mapped[str] = mapped_column(String(32), default="intermediate")
    published: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )

    lines: Mapped[list["Line"]] = relationship(
        back_populates="course", cascade="all, delete-orphan", order_by="Line.sort_order"
    )

    def tag_list(self) -> list[str]:
        try:
            v = json.loads(self.tags)
            return v if isinstance(v, list) else []
        except json.JSONDecodeError:
            return []


class Line(Base):
    __tablename__ = "lines"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    course_id: Mapped[str] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(256))
    moves_san: Mapped[str] = mapped_column(Text, default="[]")
    line_steps: Mapped[str | None] = mapped_column(Text, nullable=True)
    starting_fen: Mapped[str | None] = mapped_column(String(128), nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    chapter: Mapped[str] = mapped_column(String(128), default="")
    default_learn_depth: Mapped[int | None] = mapped_column(Integer, nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    course: Mapped["Course"] = relationship(back_populates="lines")

    def moves_list(self) -> list[str]:
        from chessapp.games.line_steps import flatten_steps

        return flatten_steps(self.get_steps())

    def get_steps(self) -> list[dict]:
        from chessapp.games.line_steps import flatten_steps, steps_from_json, steps_from_moves

        if self.line_steps:
            steps = steps_from_json(self.line_steps)
            if steps:
                return steps
        return steps_from_moves(self._raw_moves_list())

    def _raw_moves_list(self) -> list[str]:
        try:
            v = json.loads(self.moves_san)
            return v if isinstance(v, list) else []
        except json.JSONDecodeError:
            return []

    def set_steps(self, steps: list[dict]) -> None:
        from chessapp.games.line_steps import flatten_steps, steps_to_json

        self.line_steps = steps_to_json(steps)
        self.moves_san = json.dumps(flatten_steps(steps))


class MoveProgress(Base):
    __tablename__ = "move_progress"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    client_id: Mapped[str] = mapped_column(String(64), index=True)
    user_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    line_id: Mapped[str] = mapped_column(ForeignKey("lines.id", ondelete="CASCADE"), index=True)
    step_index: Mapped[int] = mapped_column(Integer, index=True)
    mastery: Mapped[float] = mapped_column(Float, default=0.0)
    times_correct: Mapped[int] = mapped_column(Integer, default=0)
    times_failed: Mapped[int] = mapped_column(Integer, default=0)
    last_studied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_review_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class StudyProfile(Base):
    __tablename__ = "study_profiles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    display_name: Mapped[str] = mapped_column(String(128))
    token: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    primary_client_id: Mapped[str] = mapped_column(String(64), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class StudySettings(Base):
    __tablename__ = "study_settings"

    client_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    daily_goal_plies: Mapped[int] = mapped_column(Integer, default=30)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class StudyDailyLog(Base):
    __tablename__ = "study_daily_logs"
    __table_args__ = (UniqueConstraint("client_id", "study_date", name="uq_daily_client_date"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    client_id: Mapped[str] = mapped_column(String(64), index=True)
    study_date: Mapped[date] = mapped_column(Date, index=True)
    plies_studied: Mapped[int] = mapped_column(Integer, default=0)
    lines_completed: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class PlatformAccount(Base):
    __tablename__ = "platform_accounts"
    __table_args__ = (
        UniqueConstraint("client_id", "provider", "provider_username", name="uq_platform_client_provider_user"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    client_id: Mapped[str] = mapped_column(String(64), index=True)
    provider: Mapped[str] = mapped_column(String(32))
    provider_username: Mapped[str] = mapped_column(String(255))
    provider_user_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    profile_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class ImportedGame(Base):
    """Cached copy of a game from Lichess or Chess.com (permanent until deleted)."""

    __tablename__ = "imported_games"
    __table_args__ = (
        UniqueConstraint("client_id", "source", "source_game_id", name="uq_imported_game_source"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    client_id: Mapped[str] = mapped_column(String(64), index=True)
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    platform_account_id: Mapped[int | None] = mapped_column(
        ForeignKey("platform_accounts.id", ondelete="SET NULL"), nullable=True, index=True
    )
    source: Mapped[str] = mapped_column(String(32), index=True)
    source_game_id: Mapped[str] = mapped_column(String(255))
    raw_pgn: Mapped[str] = mapped_column(Text)
    white_player: Mapped[str] = mapped_column(String(255), default="?")
    black_player: Mapped[str] = mapped_column(String(255), default="?")
    result: Mapped[str] = mapped_column(String(20), default="*")
    opening_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    time_class: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    time_control: Mapped[str | None] = mapped_column(String(64), nullable=True)
    played_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    analysis_game_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    analysis_run_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    analysis_complete: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    intelligence_snapshot: Mapped[str | None] = mapped_column(Text, nullable=True)
    cached_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class CoachChatSession(Base):
    __tablename__ = "coach_chat_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    client_id: Mapped[str] = mapped_column(String(64), index=True)
    title: Mapped[str] = mapped_column(String(200), default="New chat")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, index=True
    )

    messages: Mapped[list["CoachChatMessage"]] = relationship(
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="CoachChatMessage.sort_order",
    )


class CoachChatMessage(Base):
    __tablename__ = "coach_chat_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(
        ForeignKey("coach_chat_sessions.id", ondelete="CASCADE"), index=True
    )
    role: Mapped[str] = mapped_column(String(16))
    content: Mapped[str] = mapped_column(Text)
    boards_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    board_context_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    tool_calls_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)

    session: Mapped["CoachChatSession"] = relationship(back_populates="messages")


class LineProgress(Base):
    __tablename__ = "line_progress"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    client_id: Mapped[str] = mapped_column(String(64), index=True)
    line_id: Mapped[str] = mapped_column(ForeignKey("lines.id", ondelete="CASCADE"), index=True)
    mastery: Mapped[float] = mapped_column(Float, default=0.0)
    times_completed: Mapped[int] = mapped_column(Integer, default=0)
    times_failed: Mapped[int] = mapped_column(Integer, default=0)
    best_streak: Mapped[int] = mapped_column(Integer, default=0)
    current_streak: Mapped[int] = mapped_column(Integer, default=0)
    last_studied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_review_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PrepLine(Base):
    """User-owned repertoire line for chess prep (play, save, train)."""

    __tablename__ = "prep_lines"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    client_id: Mapped[str] = mapped_column(String(64), index=True)
    name: Mapped[str] = mapped_column(String(256))
    side: Mapped[str] = mapped_column(String(16), default="white")
    line_steps: Mapped[str] = mapped_column(Text, default="[]")
    starting_fen: Mapped[str | None] = mapped_column(String(128), nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    tags: Mapped[str] = mapped_column(Text, default="[]")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )

    def get_tree(self) -> dict:
        from chessapp.games.prep_tree import parse_line_storage

        root, _ = parse_line_storage(self.line_steps)
        return root

    def set_tree(self, root: dict) -> None:
        from chessapp.games.prep_tree import wrap_tree

        self.line_steps = wrap_tree(root)

    def get_steps(self) -> list[dict]:
        from chessapp.games.line_steps import steps_from_moves
        from chessapp.games.prep_tree import main_line_san

        return steps_from_moves(self.moves_list())

    def moves_list(self) -> list[str]:
        from chessapp.games.prep_tree import main_line_san

        return main_line_san(self.get_tree())

    def set_steps(self, steps: list[dict]) -> None:
        from chessapp.games.line_steps import normalize_step
        from chessapp.games.prep_tree import linear_steps_to_tree, wrap_tree

        self.line_steps = wrap_tree(linear_steps_to_tree([normalize_step(s) for s in steps]))

    def tag_list(self) -> list[str]:
        try:
            v = json.loads(self.tags)
            return v if isinstance(v, list) else []
        except json.JSONDecodeError:
            return []


# --- Analysis queue v2 (DB-backed orchestration; no in-memory running flags) ---


class AnalysisJobV2(Base):
    __tablename__ = "analysis_jobs_v2"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    client_id: Mapped[str] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(24), default="queued", index=True)  # queued|running|done|cancelled
    total: Mapped[int] = mapped_column(Integer, default=0)
    completed: Mapped[int] = mapped_column(Integer, default=0)
    failed: Mapped[int] = mapped_column(Integer, default=0)
    concurrency: Mapped[int] = mapped_column(Integer, default=5)
    rerun: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class AnalysisJobItemV2(Base):
    __tablename__ = "analysis_job_items_v2"
    __table_args__ = (
        UniqueConstraint("job_id", "imported_game_id", name="uq_analysis_job_item_v2"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("analysis_jobs_v2.id", ondelete="CASCADE"), index=True)
    imported_game_id: Mapped[int] = mapped_column(
        ForeignKey("imported_games.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[str] = mapped_column(String(24), default="pending", index=True)  # pending|running|done|failed
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class PrepLineProgress(Base):
    __tablename__ = "prep_line_progress"
    __table_args__ = (UniqueConstraint("client_id", "prep_line_id", name="uq_prep_line_progress"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    client_id: Mapped[str] = mapped_column(String(64), index=True)
    prep_line_id: Mapped[str] = mapped_column(ForeignKey("prep_lines.id", ondelete="CASCADE"), index=True)
    mastery: Mapped[float] = mapped_column(Float, default=0.0)
    times_completed: Mapped[int] = mapped_column(Integer, default=0)
    times_failed: Mapped[int] = mapped_column(Integer, default=0)
    best_streak: Mapped[int] = mapped_column(Integer, default=0)
    current_streak: Mapped[int] = mapped_column(Integer, default=0)
    last_studied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_review_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PrepMoveProgress(Base):
    __tablename__ = "prep_move_progress"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    client_id: Mapped[str] = mapped_column(String(64), index=True)
    prep_line_id: Mapped[str] = mapped_column(ForeignKey("prep_lines.id", ondelete="CASCADE"), index=True)
    step_index: Mapped[int] = mapped_column(Integer, index=True)
    mastery: Mapped[float] = mapped_column(Float, default=0.0)
    times_correct: Mapped[int] = mapped_column(Integer, default=0)
    times_failed: Mapped[int] = mapped_column(Integer, default=0)
    last_studied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_review_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
