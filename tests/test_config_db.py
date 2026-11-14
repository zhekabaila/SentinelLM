"""Test konfigurasi dan skema database."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from soc_assistant.config import PROJECT_ROOT, settings
from soc_assistant.db.schema import get_meta, init_db, set_meta


def test_resolved_paths_are_absolute(monkeypatch):
    monkeypatch.setattr(settings, "DB_PATH", "data/soc.db")
    assert settings.resolved_db_path().is_absolute()
    assert settings.resolved_db_path() == PROJECT_ROOT / "data" / "soc.db"
    assert settings.resolved_path("config/assets.yaml").is_absolute()


def test_assets_file_exists():
    assert (PROJECT_ROOT / "config" / "assets.yaml").exists()


def test_schema_creates_all_tables(conn):
    tables = {
        row[0]
        for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
    }
    assert {
        "alerts",
        "alert_groups",
        "labels",
        "eval_runs",
        "triage_results",
        "analyst_feedback",
        "app_meta",
        "migration_log",
    } <= tables


def test_unique_group_window_index(conn):
    import pytest

    values = (
        "k",
        1,
        "sig",
        "cat",
        2,
        "1.1.1.1",
        "2.2.2.2",
        "[]",
        "2026-11-20T08:00:00Z",
        "2026-11-20T08:00:10Z",
        2,
    )
    sql = """INSERT INTO alert_groups
             (group_key, signature_id, signature, category, source_severity,
              src_ip, dst_ip, dst_ports, first_ts, last_ts, alert_count)
             VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"""
    conn.execute(sql, values)
    conn.commit()
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(sql, values)


def test_meta_roundtrip(conn):
    assert get_meta(conn, "missing") is None
    set_meta(conn, "split_frozen", "1")
    conn.commit()
    assert get_meta(conn, "split_frozen") == "1"


def test_init_db_migrates_old_triage_table(tmp_path, monkeypatch):
    path = tmp_path / "old.db"
    old = sqlite3.connect(path)
    old.execute(
        """CREATE TABLE triage_results (
             id INTEGER PRIMARY KEY AUTOINCREMENT,
             group_id INTEGER NOT NULL,
             run_id INTEGER NOT NULL,
             valid_json INTEGER NOT NULL DEFAULT 1,
             raw_response TEXT NOT NULL
           )"""
    )
    old.commit()
    old.close()

    assert init_db(path) is True
    check = sqlite3.connect(path)
    columns = {row[1] for row in check.execute("PRAGMA table_info(triage_results)")}
    check.close()
    assert "inconsistent" in columns
