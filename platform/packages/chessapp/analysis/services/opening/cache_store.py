"""PostgreSQL persistence for normalized OpeningInfo blobs."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from chessapp.analysis.models.opening_cache import OpeningCache
from chessapp.analysis.schemas.opening import OpeningInfo


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(dt: datetime) -> datetime:
    """SQLite returns naive datetimes; cache writes use UTC-aware."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def get_cached(session: Session, cache_key: str) -> OpeningInfo | None:
    row = session.get(OpeningCache, cache_key)
    if row is None:
        return None
    if _as_utc(row.expires_at) <= _utcnow():
        session.delete(row)
        session.flush()
        return None
    try:
        return OpeningInfo.model_validate_json(row.payload_json)
    except Exception:
        session.delete(row)
        session.flush()
        return None


def set_cached(
    session: Session,
    *,
    cache_key: str,
    provider: str,
    info: OpeningInfo,
    ttl_seconds: int,
) -> None:
    expires = _utcnow() + timedelta(seconds=max(60, ttl_seconds))
    payload = info.model_dump_json(by_alias=True)
    existing = session.get(OpeningCache, cache_key)
    if existing:
        existing.provider = provider
        existing.payload_json = payload
        existing.expires_at = expires
    else:
        session.add(
            OpeningCache(
                cache_key=cache_key,
                provider=provider,
                payload_json=payload,
                expires_at=expires,
            )
        )
