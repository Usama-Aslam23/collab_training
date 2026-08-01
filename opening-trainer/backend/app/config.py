import os
from pathlib import Path

from dotenv import load_dotenv

_BACKEND_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(_BACKEND_ROOT / ".env")


def data_dir() -> Path:
    return _BACKEND_ROOT / "data"


def courses_json_path() -> Path:
    return data_dir() / "courses.json"


def database_url() -> str:
    url = os.environ.get("DATABASE_URL", "").strip()
    if url:
        return url
    return f"sqlite:///{data_dir() / 'trainer.db'}"


def is_sqlite() -> bool:
    return database_url().startswith("sqlite")


def is_postgres() -> bool:
    return database_url().startswith("postgresql")


def cors_origins() -> list[str]:
    raw = os.environ.get(
        "CORS_ORIGINS",
        "http://localhost:3000,http://127.0.0.1:3000,http://localhost:3001,http://127.0.0.1:3001",
    )
    return [o.strip() for o in raw.split(",") if o.strip()]


def admin_api_key() -> str:
    return os.environ.get("ADMIN_API_KEY", "dev-admin-change-me")


def lichess_api_base_url() -> str:
    return os.environ.get("LICHESS_API_BASE_URL", "https://lichess.org")


def chesscom_api_base_url() -> str:
    return os.environ.get("CHESSCOM_API_BASE_URL", "https://api.chess.com")


def external_api_timeout_seconds() -> float:
    return float(os.environ.get("EXTERNAL_API_TIMEOUT_SECONDS", "45"))


def lichess_token() -> str | None:
    v = os.environ.get("LICHESS_TOKEN", "").strip()
    return v or None


def chessapp_api_base_url() -> str:
    return os.environ.get("CHESSAPP_API_URL", "http://127.0.0.1:8001").rstrip("/")


def chessapp_user_id() -> int:
    return int(os.environ.get("CHESSAPP_USER_ID", "1"))


def analysis_max_parallel() -> int:
    return max(1, min(4, int(os.environ.get("ANALYSIS_MAX_PARALLEL", "2"))))


def openai_api_key() -> str | None:
    v = os.environ.get("OPENAI_API_KEY", "").strip()
    return v or None


def chat_model() -> str:
    return os.environ.get("CHAT_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini"
