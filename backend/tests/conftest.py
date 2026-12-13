import os
import sys

# Windows consoles default to cp1252, which cannot print Telugu (pytest -s).
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

# The default test-suite runs against the mock engines so it is fast and needs no
# models. Environment variables override backend/.env. Real-model tests live in
# tests/test_models_integration.py and are opt-in (RUN_MODEL_TESTS=1).
os.environ["TRANSLATION_ENGINE"] = "mock"
os.environ["TRANSLITERATION_ENGINE"] = "mock"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import create_app  # noqa: E402


@pytest.fixture()
def client():
    # Context manager runs the lifespan, so the pipeline is built like in production.
    with TestClient(create_app()) as c:
        yield c
