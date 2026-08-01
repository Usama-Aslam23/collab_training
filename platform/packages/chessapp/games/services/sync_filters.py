from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timezone

VALID_TIME_CLASSES = frozenset({"bullet", "blitz", "rapid", "daily", "classical", "correspondence"})


def ensure_utc_aware(dt: datetime | None) -> datetime | None:
    """SQLite may return naive datetimes; external APIs use UTC-aware."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)

# UI "daily" maps to these provider-specific values when filtering
CHESSCOM_TIME_CLASSES = {
    "bullet": {"bullet"},
    "blitz": {"blitz"},
    "rapid": {"rapid"},
    "daily": {"daily"},
    "classical": {"classical"},
    "correspondence": {"daily"},
}

LICHESS_PERF_TYPES = {
    "bullet": "bullet",
    "blitz": "blitz",
    "rapid": "rapid",
    "daily": "correspondence",
    "classical": "classical",
    "correspondence": "correspondence",
}


@dataclass(frozen=True)
class SyncFilters:
    max_games: int = 20
    time_classes: tuple[str, ...] = ("blitz", "rapid", "daily")
    since: datetime | None = None
    until: datetime | None = None
    incremental: bool = False

    @classmethod
    def from_request(
        cls,
        *,
        max_games: int,
        time_classes: list[str] | None,
        since_date: date | None,
        until_date: date | None,
        incremental: bool,
        last_synced_at: datetime | None,
    ) -> SyncFilters:
        classes = normalize_time_classes(time_classes or ["blitz", "rapid", "daily"])
        since = None
        until = None
        if since_date:
            since = datetime.combine(since_date, time.min, tzinfo=timezone.utc)
        if until_date:
            until = datetime.combine(until_date, time.max.replace(microsecond=0), tzinfo=timezone.utc)
        if incremental and last_synced_at and since is None:
            since = ensure_utc_aware(last_synced_at)
        if since is not None:
            since = ensure_utc_aware(since)
        if until is not None:
            until = ensure_utc_aware(until)
        return cls(
            max_games=max(1, min(max_games, 500)),
            time_classes=classes,
            since=since,
            until=until,
            incremental=incremental,
        )


def normalize_time_classes(raw: list[str]) -> tuple[str, ...]:
    out: list[str] = []
    for item in raw:
        key = item.lower().strip()
        if key in VALID_TIME_CLASSES and key not in out:
            out.append(key)
    return tuple(out) if out else ("blitz", "rapid", "daily")


def chesscom_allowed_time_classes(classes: tuple[str, ...]) -> set[str]:
    allowed: set[str] = set()
    for c in classes:
        allowed |= CHESSCOM_TIME_CLASSES.get(c, {c})
    return allowed


def lichess_perf_type_param(classes: tuple[str, ...]) -> str | None:
    perfs: list[str] = []
    for c in classes:
        p = LICHESS_PERF_TYPES.get(c)
        if p and p not in perfs:
            perfs.append(p)
    return ",".join(perfs) if perfs else None
