import os
from pathlib import Path

from chessapp.shared.config import settings


def courses_json_path() -> Path:
    override = os.environ.get("COURSES_JSON_PATH", "").strip()
    if override:
        return Path(override)
    return settings().data_dir() / "courses.json"


def admin_api_key() -> str:
    return os.environ.get("ADMIN_API_KEY", "dev-admin-change-me")
