from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

from sqlalchemy import create_engine, event, inspect, select, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import NullPool

from chessapp.shared.config import settings


class Base(DeclarativeBase):
    pass


def _ensure_sqlite_parent_dir(url: str) -> None:
    if url.startswith("sqlite:///"):
        db_path = Path(url.removeprefix("sqlite:///"))
        db_path.parent.mkdir(parents=True, exist_ok=True)


def _engine():
    cfg = settings()
    url = cfg.database_url
    if cfg.is_sqlite():
        _ensure_sqlite_parent_dir(url)
        # NullPool: one connection per checkout, released on session.close().
        # Avoids pooled connections holding read transactions during long analysis polls.
        eng = create_engine(
            url,
            connect_args={"check_same_thread": False, "timeout": 60},
            poolclass=NullPool,
        )

        @event.listens_for(eng, "connect")
        def _sqlite_pragma(dbapi_conn, _connection_record) -> None:
            cursor = dbapi_conn.cursor()
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA busy_timeout=60000")
            cursor.close()

        return eng

    return create_engine(url, pool_pre_ping=True, pool_size=5, max_overflow=10)


engine = _engine()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    # Order: users first, then tables with FK to users / cross-package refs.
    import chessapp.shared.models.user  # noqa: F401
    import chessapp.games.models  # noqa: F401
    import chessapp.analysis.models  # noqa: F401
    import chessapp.insights.models  # noqa: F401

    Base.metadata.create_all(bind=engine, checkfirst=True)
    if settings().is_sqlite():
        _sqlite_bootstrap()
    else:
        _postgres_bootstrap()


def _sqlite_add_column_if_missing(table: str, column: str, ddl: str) -> None:
    insp = inspect(engine)
    if table not in insp.get_table_names():
        return
    cols = {c["name"] for c in insp.get_columns(table)}
    if column not in cols:
        with engine.begin() as conn:
            conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {ddl}"))


def _sqlite_bootstrap() -> None:
    _sqlite_add_column_if_missing("analysis_jobs_v2", "rerun", "rerun INTEGER NOT NULL DEFAULT 0")
    _sqlite_add_column_if_missing("imported_games", "user_id", "user_id INTEGER")
    _sqlite_add_column_if_missing("imported_games", "analysis_run_id", "analysis_run_id INTEGER")
    _sqlite_add_column_if_missing("study_profiles", "user_id", "user_id INTEGER")

    from chessapp.shared.models.user import User
    from chessapp.shared.users import get_or_create_user_for_client_id

    with SessionLocal() as db:
        from chessapp.games.models import ImportedGame, StudyProfile

        for profile in db.execute(select(StudyProfile)).scalars().all():
            if profile.user_id is None:
                user = get_or_create_user_for_client_id(
                    db, profile.primary_client_id, display_name=profile.display_name
                )
                profile.user_id = user.id

        for user in db.execute(select(User).where(User.primary_client_id.is_(None))).scalars().all():
            if user.display_name:
                user.primary_client_id = f"legacy-user-{user.id}"
            else:
                user.primary_client_id = f"legacy-user-{user.id}"
                user.display_name = "default"

        for row in db.execute(
            select(ImportedGame.client_id).where(ImportedGame.user_id.is_(None)).distinct()
        ).scalars():
            if not row:
                continue
            uid = get_or_create_user_for_client_id(db, row).id
            db.execute(
                text("UPDATE imported_games SET user_id = :uid WHERE client_id = :cid AND user_id IS NULL"),
                {"uid": uid, "cid": row},
            )

        db.commit()


def _pg_add_column_if_missing(table: str, column: str, ddl: str) -> None:
    insp = inspect(engine)
    if table not in insp.get_table_names():
        return
    cols = {c["name"] for c in insp.get_columns(table)}
    if column not in cols:
        with engine.begin() as conn:
            conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {ddl}"))


def _postgres_bootstrap() -> None:
    """
    Platform expects `users.display_name` and `users.primary_client_id`.

    If you already have an existing Postgres schema (e.g. legacy backend) with a
    `users.username` column, we add the missing platform columns and backfill
    them so the platform can resolve users by `client_id`.
    """
    insp = inspect(engine)
    if "users" not in insp.get_table_names():
        return

    _pg_add_column_if_missing("users", "display_name", "display_name VARCHAR(128) NOT NULL DEFAULT ''")
    _pg_add_column_if_missing("users", "primary_client_id", "primary_client_id VARCHAR(64)")

    cols = {c["name"] for c in insp.get_columns("users")}
    if "username" in cols:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE users ALTER COLUMN username SET DEFAULT ''"))
            conn.execute(
                text(
                    """
                    UPDATE users
                    SET
                      display_name = COALESCE(NULLIF(display_name, ''), username),
                      primary_client_id = COALESCE(primary_client_id, username),
                      username = COALESCE(NULLIF(username, ''), primary_client_id, '')
                    WHERE username IS NULL OR username = ''
                    """
                )
            )

    _pg_add_column_if_missing("analysis_jobs_v2", "rerun", "rerun BOOLEAN NOT NULL DEFAULT false")
    _pg_add_column_if_missing("imported_games", "user_id", "user_id INTEGER")
    _pg_add_column_if_missing("study_profiles", "user_id", "user_id INTEGER")

    # Best-effort unique index for lookups; skip if it already exists.
    with engine.begin() as conn:
        conn.execute(
            text(
                "CREATE UNIQUE INDEX IF NOT EXISTS ix_users_primary_client_id ON users (primary_client_id)"
            )
        )

    from chessapp.shared.users import get_or_create_user_for_client_id

    with SessionLocal() as db:
        from chessapp.games.models import ImportedGame, StudyProfile

        for profile in db.execute(select(StudyProfile)).scalars().all():
            if profile.user_id is None:
                user = get_or_create_user_for_client_id(
                    db, profile.primary_client_id, display_name=profile.display_name
                )
                profile.user_id = user.id

        for row in db.execute(
            select(ImportedGame.client_id).where(ImportedGame.user_id.is_(None)).distinct()
        ).scalars():
            if not row:
                continue
            uid = get_or_create_user_for_client_id(db, row).id
            db.execute(
                text(
                    "UPDATE imported_games SET user_id = :uid "
                    "WHERE client_id = :cid AND user_id IS NULL"
                ),
                {"uid": uid, "cid": row},
            )

        db.commit()
