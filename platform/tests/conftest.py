"""Shared test path setup for platform packages."""

from __future__ import annotations

import os
import sys
from pathlib import Path

_PLATFORM_ROOT = Path(__file__).resolve().parents[1]
_PACKAGES = _PLATFORM_ROOT / "packages"
if str(_PACKAGES) not in sys.path:
    sys.path.insert(0, str(_PACKAGES))

os.environ.setdefault(
    "DATABASE_URL", f"sqlite:///{_PLATFORM_ROOT / 'data' / 'test_platform.db'}"
)
