"""Database schema and connection utilities."""

import sqlite3
from pathlib import Path
from soc_assistant.config import settings

BASE_DIR = Path(__file__).resolve().parent.parent.parent


def get_connection():
    """Get a database connection with foreign keys enabled."""
    db_path = settings.DB_PATH
    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Initialize database with schema."""
    db_path = settings.DB_PATH
    schema_path = BASE_DIR / "src" / "soc_assistant" / "db" / "schema.sql"

    if not schema_path.exists():
        print(f"Error: schema file not found: {schema_path}")
        return False

    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA foreign_keys = ON;")

    with open(schema_path, "r", encoding="utf-8") as f:
        schema_sql = f.read()

    conn.executescript(schema_sql)
    conn.commit()
    conn.close()

    print(f"Database initialized at: {db_path}")
    return True
