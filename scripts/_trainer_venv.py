"""Re-exec the current script with opening-trainer backend venv when openai is missing."""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VENV_PYTHON = ROOT / "opening-trainer" / "backend" / ".venv" / "bin" / "python"


def reexec_with_trainer_venv_if_needed() -> None:
    try:
        import openai  # noqa: F401
    except ImportError:
        if VENV_PYTHON.is_file():
            os.execv(str(VENV_PYTHON), [str(VENV_PYTHON), *sys.argv])
        print(
            "openai is not installed. Use:\n"
            f"  {VENV_PYTHON} {' '.join(sys.argv)}",
            file=sys.stderr,
        )
        raise SystemExit(1) from None
