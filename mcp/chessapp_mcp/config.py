import os


def opening_trainer_url() -> str:
    return os.environ.get("OPENING_TRAINER_API_URL", "http://127.0.0.1:8000").rstrip("/")


def chessapp_api_url() -> str:
    return os.environ.get("CHESSAPP_API_URL", "http://127.0.0.1:8001").rstrip("/")


def chessapp_user_id() -> int:
    return int(os.environ.get("CHESSAPP_USER_ID", "1"))


def default_client_id() -> str | None:
    v = os.environ.get("DEFAULT_CLIENT_ID", "").strip()
    return v or None
