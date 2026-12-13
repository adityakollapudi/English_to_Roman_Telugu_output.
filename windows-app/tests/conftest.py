import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # GUI tests without showing windows
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

import pytest


@pytest.fixture(autouse=True)
def isolated_config(tmp_path, monkeypatch):
    """Never touch the real %APPDATA%\\TeluguConnect during tests."""
    monkeypatch.setenv("TELUGUCONNECT_CONFIG_DIR", str(tmp_path / "config"))
    return tmp_path / "config"
