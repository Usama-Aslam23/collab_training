import os

from chessapp.shared.config import settings as _platform_settings


def platform_api_url() -> str:
    return os.environ.get(
        "PLATFORM_API_URL",
        os.environ.get("OPENING_TRAINER_API_URL", _platform_settings().chessapp_api_url),
    ).rstrip("/")


def opening_trainer_url() -> str:
    return platform_api_url()


def chessapp_api_url() -> str:
    return platform_api_url()


def default_client_id() -> str | None:
    v = os.environ.get("DEFAULT_CLIENT_ID", "").strip()
    return v or None
