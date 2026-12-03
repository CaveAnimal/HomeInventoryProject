"""Shared test setup (QW-4, decision PD-17).

1. Test data isolation: every test module points the app at ``test-data/``,
   never at the live ``data/`` folder. Set here too, so it is in place before
   any ``app`` module reads the environment at import time.
2. Connection cleanup: every SQLite connection opened through
   ``app.database.connect`` is closed after each test, even when the test
   fails part-way. On Windows an open connection locks the database file, and
   the next test's ``reset_db()`` could not delete it (WinError 32).
3. ``fake_llm`` fixture: a test double registered under an LLM provider name,
   so uploads create suggestions without a model server and without any
   test-only switch in app code.
"""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

os.environ["HOME_INVENTORY_DATA"] = str(ROOT / "test-data")
os.environ["HOME_INVENTORY_DB"] = str(ROOT / "test-data" / "test.sqlite3")
os.environ.setdefault("VISION_PROVIDER", "heuristic")

import pytest

from app import database

_open_connections: list = []  # cleared after every test
_real_connect = database.connect


def _tracking_connect(*args, **kwargs):
    conn = _real_connect(*args, **kwargs)
    _open_connections.append(conn)
    return conn


# Replace before the test modules and app.main import it by name.
database.connect = _tracking_connect


@pytest.fixture(autouse=True)
def close_db_connections():
    yield
    for conn in list(_open_connections):
        try:
            conn.close()
        except Exception:
            pass
    _open_connections.clear()


@pytest.fixture
def fake_llm(monkeypatch):
    """Use the fake LLM vision provider for this test (PD-17)."""
    from fakes import FakeLLMVisionProvider

    fake = FakeLLMVisionProvider()
    monkeypatch.setenv("VISION_PROVIDER", "ollama")
    monkeypatch.setattr("app.main.get_provider", lambda *args, **kwargs: fake)
    monkeypatch.setattr("app.services.vision.get_provider", lambda *args, **kwargs: fake)
    return fake
