from collections.abc import Generator

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import database_url, is_sqlite


class Base(DeclarativeBase):
    pass


def _engine():
    url = database_url()
    if is_sqlite():
        eng = create_engine(
            url,
            connect_args={"check_same_thread": False, "timeout": 30},
            pool_pre_ping=True,
        )

        @event.listens_for(eng, "connect")
        def _sqlite_pragma(dbapi_conn, _connection_record) -> None:
            cursor = dbapi_conn.cursor()
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA busy_timeout=30000")
            cursor.close()

        return eng

    return create_engine(
        url,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=10,
    )


engine = _engine()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _sqlite_column_bootstrap() -> None:
    """Legacy SQLite-only patches for DBs created before Alembic."""
    from . import models  # noqa: F401
    from .config import data_dir

    data_dir().mkdir(parents=True, exist_ok=True)
    insp = inspect(engine)

    if "lines" in insp.get_table_names():
        cols = {c["name"] for c in insp.get_columns("lines")}
        if "line_steps" not in cols:
            with engine.begin() as conn:
                conn.execute(text("ALTER TABLE lines ADD COLUMN line_steps TEXT"))
        if "chapter" not in cols:
            with engine.begin() as conn:
                conn.execute(text("ALTER TABLE lines ADD COLUMN chapter VARCHAR(128) DEFAULT ''"))
        if "default_learn_depth" not in cols:
            with engine.begin() as conn:
                conn.execute(text("ALTER TABLE lines ADD COLUMN default_learn_depth INTEGER"))

    if "imported_games" in insp.get_table_names():
        ig_cols = {c["name"] for c in insp.get_columns("imported_games")}
        ig_migrations = [
            ("time_class", "VARCHAR(32)"),
            ("time_control", "VARCHAR(64)"),
            ("analysis_game_id", "INTEGER"),
            ("analysis_complete", "BOOLEAN DEFAULT 0"),
            ("intelligence_snapshot", "TEXT"),
            ("cached_at", "DATETIME"),
            ("updated_at", "DATETIME"),
        ]
        for col, col_type in ig_migrations:
            if col not in ig_cols:
                with engine.begin() as conn:
                    conn.execute(text(f"ALTER TABLE imported_games ADD COLUMN {col} {col_type}"))
        if "cached_at" in {c["name"] for c in insp.get_columns("imported_games")}:
            with engine.begin() as conn:
                conn.execute(
                    text(
                        "UPDATE imported_games SET cached_at = created_at "
                        "WHERE cached_at IS NULL"
                    )
                )
                conn.execute(
                    text(
                        "UPDATE imported_games SET updated_at = created_at "
                        "WHERE updated_at IS NULL"
                    )
                )


def init_db() -> None:
    from . import models  # noqa: F401

    Base.metadata.create_all(bind=engine, checkfirst=True)
    if is_sqlite():
        _sqlite_column_bootstrap()
