"""Fixture pytest bersama.

Semua test memakai database sementara; ``data/soc.db`` produksi tidak pernah
disentuh.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from soc_assistant.config import settings
from soc_assistant.db.schema import get_connection, init_db

PROJECT_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def force_local_provider(monkeypatch):
    """Test tidak boleh memakai provider cloud dari ``.env``.

    Test klien cloud memakai parameter eksplisit dan httpx palsu.
    """
    monkeypatch.setattr(settings, "LLM_PROVIDER", "ollama")


@pytest.fixture
def db_path(tmp_path, monkeypatch):
    """DB sementara; monkeypatch settings.DB_PATH agar modul memakainya."""
    path = tmp_path / "test.db"
    monkeypatch.setattr(settings, "DB_PATH", str(path))
    init_db()
    return path


@pytest.fixture
def conn(db_path):
    connection = get_connection()
    yield connection
    connection.close()


@pytest.fixture
def sample_events():
    path = PROJECT_ROOT / "data" / "samples" / "eve_sample.json"
    return json.loads(path.read_text(encoding="utf-8"))
