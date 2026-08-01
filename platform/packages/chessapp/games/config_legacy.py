"""Trainer-style config helpers for migrated services."""

from chessapp.shared.config import settings as _settings


def database_url() -> str:
    return _settings().database_url


def is_sqlite() -> bool:
    return _settings().is_sqlite()


def chessapp_api_base_url() -> str:
    return _settings().chessapp_api_url.rstrip("/")


def analysis_max_parallel() -> int:
    # Cap concurrent game analyses to a reasonable upper bound.
    cap = max(1, min(32, _settings().analysis_max_parallel))
    if _settings().is_sqlite():
        return 1
    return cap


def lichess_token() -> str | None:
    return _settings().lichess_token


def lichess_api_base_url() -> str:
    return _settings().lichess_api_base_url


def chesscom_api_base_url() -> str:
    return _settings().chesscom_api_base_url


def external_api_timeout_seconds() -> float:
    return _settings().external_api_timeout_seconds
