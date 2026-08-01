"""Platform root resolution must point at platform/, not repo root."""

from pathlib import Path

from chessapp.shared import config as shared_config


def test_shared_config_platform_root():
    root = shared_config._PLATFORM_ROOT
    assert root.name == "platform"
    assert (root / ".env").is_file() or (root / "data" / "platform.db").is_file()
    assert (root / "packages" / "chessapp" / "shared" / "config.py").samefile(
        Path(shared_config.__file__).resolve()
    )
