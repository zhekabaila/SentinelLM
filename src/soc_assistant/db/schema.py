"""Utilitas koneksi dan inisialisasi database SQLite."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Optional

from soc_assistant.config import settings

SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"


def _connect_raw(db_path: Path | str) -> sqlite3.Connection:
    path = Path(db_path)
    if str(path) != ":memory:":
        path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 30000;")
    # WAL tidak berlaku untuk database in-memory.
    if str(path) != ":memory:":
        conn.execute("PRAGMA journal_mode = WAL;")
    return conn


def get_connection(db_path: Optional[str | Path] = None) -> sqlite3.Connection:
    """Buka koneksi dengan foreign keys, WAL, dan busy timeout aktif."""
    target = Path(db_path) if db_path is not None else settings.resolved_db_path()
    return _connect_raw(target)


def _ensure_migrations(conn: sqlite3.Connection) -> None:
    """Tambahkan kolom/tabel yang belum ada pada database lama."""
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(triage_results)")}
    if "inconsistent" not in columns:
        conn.execute(
            "ALTER TABLE triage_results ADD COLUMN inconsistent INTEGER NOT NULL DEFAULT 0"
        )


def init_db(db_path: Optional[str | Path] = None) -> bool:
    """Inisialisasi skema database (idempotent)."""
    if not SCHEMA_PATH.exists():
        print(f"Error: schema file not found: {SCHEMA_PATH}")
        return False

    conn = _connect_raw(Path(db_path) if db_path is not None else settings.resolved_db_path())
    try:
        schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
        conn.executescript(schema_sql)
        _ensure_migrations(conn)
        conn.commit()
    finally:
        conn.close()
    return True


def get_meta(conn: sqlite3.Connection, key: str) -> Optional[str]:
    """Baca nilai metadata aplikasi."""
    row = conn.execute("SELECT value FROM app_meta WHERE key = ?", (key,)).fetchone()
    return None if row is None else row["value"]


def set_meta(conn: sqlite3.Connection, key: str, value: str) -> None:
    """Tulis nilai metadata aplikasi."""
    conn.execute(
        """INSERT INTO app_meta (key, value) VALUES (?, ?)
           ON CONFLICT(key) DO UPDATE SET value = excluded.value,
             updated_at = strftime('%Y-%m-%dT%H:%M:%fZ','now')""",
        (key, value),
    )
