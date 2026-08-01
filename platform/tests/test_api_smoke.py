"""Smoke tests for the unified platform API."""

from __future__ import annotations

import os
from pathlib import Path

_PLATFORM_ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_PLATFORM_ROOT / 'data' / 'test_platform.db'}")


def test_app_imports():
    from chessapp.api.main import app

    assert app.title == "Chessapp Platform API"


def test_health_route():
    from fastapi.testclient import TestClient
    from chessapp.api.main import app

    with TestClient(app) as client:
        res = client.get("/health")
        assert res.status_code == 200
        assert res.json()["status"] == "ok"
