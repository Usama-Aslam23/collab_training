from fastapi import HTTPException, Security
from fastapi.security import APIKeyHeader

from chessapp.study.config import admin_api_key

_admin_header = APIKeyHeader(name="X-Admin-Key", auto_error=False)


def require_admin(key: str | None = Security(_admin_header)) -> None:
    expected = admin_api_key()
    if not key or key != expected:
        raise HTTPException(status_code=401, detail="Invalid or missing admin API key")
