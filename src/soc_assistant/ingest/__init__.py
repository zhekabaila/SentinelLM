"""Ingest module - Membaca file EVE JSON ke database.

Fungsi:
- Membaca file EVE JSON (mode batch dari file, mode tail untuk live, mode replay untuk demo).
- Hanya memproses event dengan event_type == "alert".
- Idempotent: event_id = sha1(timestamp + flow_id + signature_id + src + dst); duplikat diabaikan.
"""

import hashlib
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

import yaml

from soc_assistant.config import settings

BASE_DIR = Path(__file__).parent.parent.parent


def sha1_deterministik(timestamp, flow_id, signature_id, src, dst):
    """Menghasilkan event_id deterministik (idempotent).

    Formula: sha1(timestamp + flow_id + signature_id + src + dst)
    """
    data = f"{timestamp}{flow_id}{signature_id}{src}{dst}"
    return hashlib.sha1(data.encode("utf-8")).hexdigest()


def normalize_alert(raw_event):
    """Mennormalisasi field EVE ke skema internal database.

    Mapping field EVE ke skema internal (lihat DATABASE.md tabel `alerts`):
    - timestamp→ts (UTC ISO8601)
    - src_ip, src_port
    - dest_ip→dst_ip, dest_port→dst_port
    - proto
    - alert.signature_id
    - alert.signature
    - alert.category
    - alert.severity→source_severity (1=tinggi, 2=sedang, 3=rendah)
    - http.* fields
    - payload_printable→payload_excerpt (dipotong 500 karakter)
    """
    if not raw_event or raw_event.get("event_type") != "alert":
        return None

    # Timestamp ke ISO8601 UTC
    ts_raw = raw_event.get("timestamp", "")
    try:
        # Pastikan format UTC ISO8601
        dt = datetime.fromisoformat(ts_raw.replace("Z", "+00:00"))
        ts = dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
    except (ValueError, AttributeError):
        ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"

    # IP dan Port
    src_ip = raw_event.get("src_ip", "")
    src_port = raw_event.get("src_port")
    dest_ip = raw_event.get("dest_ip", raw_event.get("dest_ip", ""))
    dest_port = raw_event.get("dest_port")
    proto = raw_event.get("proto", "")

    # Alert fields
    signature_id = raw_event.get("signature_id", 0)
    signature = raw_event.get("signature", "")
    category = raw_event.get("category", "")
    # Suricata severity: 1=tinggi, 2=sedang, 3=rendah
    alert_severity = raw_event.get("alert", {}).get("severity", 0)
    # Mapping: 1=tinggi, 2=sedang, 3=rendah → info/low/medium/high/critical
    # Sesuai LAB_SETUP.md bagian 5
    severity_map = {1: "high", 2: "medium", 3: "low", 0: "info"}
    source_severity = severity_map.get(alert_severity, "info")

    # HTTP fields (opsional)
    http_method = raw_event.get("http", {}).get("method", "")
    http_url = raw_event.get("http", {}).get("url", "")
    http_status = raw_event.get("http", {}).get("status", "")
    user_agent = raw_event.get("http", {}).get("user_agent", "")

    # Payload excerpt, dipotong 500 karakter
    payload_printable = raw_event.get("payload_printable", "")
    payload_excerpt = payload_printable[:500] if payload_printable else ""

    # Buat event_id deterministik
    event_id = sha1_deterministik(
        ts, raw_event.get("flow_id", ""), signature_id,
        src_ip, dest_ip
    )

    return {
        "event_id": event_id,
        "source": "suricata",
        "ts": ts,
        "src_ip": src_ip,
        "src_port": src_port,
        "dst_ip": dest_ip,
        "dst_port": dest_port,
        "proto": proto,
        "signature_id": signature_id,
        "signature": signature,
        "category": category,
        "source_severity": source_severity,
        "http_method": http_method,
        "http_url": http_url,
        "http_status": http_status,
        "user_agent": user_agent,
        "payload_excerpt": payload_excerpt,
        "raw_json": json.dumps(raw_event, ensure_ascii=False),  # Simpan JSON asli
    }


def ingest_file(eve_file_path, db_path=None):
    """Mengumpulkan file EVE JSON ke database.

    Args:
        eve_file_path: Path ke file eve.json
        db_path: Path ke database SQLite (default: dari .env DB_PATH)

    Returns:
        Jumlah alert yang di-ingest, jumlah duplikat yang diabaikan
    """
    if db_path is None:
        db_path = settings.DB_PATH

    # Baca file EVE JSON
    try:
        with open(eve_file_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        print(f"Error: file not found: {eve_file_path}")
        return 0, 0
    except json.JSONDecodeError as e:
        print(f"Error: invalid JSON file: {e}")
        return 0, 0

    # Pastikan database dan tabel ada
    _init_db(db_path)

    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA foreign_keys = ON;")

    # Dapatkan daftar event_id yang sudah ada (untuk idempotensi)
    existing_ids = set()
    cursor = conn.execute("SELECT event_id FROM alerts")
    for row in cursor:
        existing_ids.add(row[0])

    # Proses setiap event
    ingested = 0
    duplicates = 0
    skipped_non_alert = 0

    # Normalisasi tipe data: data bisa berupa list atau dict
    events = data if isinstance(data, list) else [data]

    for raw_event in events:
        normalized = normalize_alert(raw_event)
        if normalized is None:
            skipped_non_alert += 1
            continue

        # Cek idempotensi
        if normalized["event_id"] in existing_ids:
            duplicates += 1
            continue

        # Simpan ke database
        try:
            conn.execute(
                """INSERT OR IGNORE INTO alerts 
                   (event_id, source, ts, src_ip, src_port, dst_ip, dst_port,
                    proto, signature_id, signature, category, source_severity,
                    http_method, http_url, http_status, user_agent, 
                    payload_excerpt, raw_json, group_id)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL)""",
                (
                    normalized["event_id"],
                    normalized["source"],
                    normalized["ts"],
                    normalized["src_ip"],
                    normalized["src_port"],
                    normalized["dst_ip"],
                    normalized["dst_port"],
                    normalized["proto"],
                    normalized["signature_id"],
                    normalized["signature"],
                    normalized["category"],
                    normalized["source_severity"],
                    normalized["http_method"],
                    normalized["http_url"],
                    normalized["http_status"],
                    normalized["user_agent"],
                    normalized["payload_excerpt"],
                    normalized["raw_json"],
                ),
            )
            existing_ids.add(normalized["event_id"])
            ingested += 1
        except sqlite3.IntegrityError:
            duplicates += 1

    conn.commit()
    conn.close()

    print(f"  Di-ingest: {ingested} alert baru, {duplicates} duplikat diabaikan, {skipped_non_alert} bukan event alert")
    return ingested, duplicates


def _init_db(db_path):
    """Inisialisasi skema database jika belum ada."""
    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA foreign_keys = ON;")

    # Tabel alerts (normalized EVE alerts)
    conn.execute("""
    CREATE TABLE IF NOT EXISTS alerts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        event_id TEXT NOT NULL UNIQUE,
        source TEXT NOT NULL DEFAULT 'suricata',
        ts TEXT NOT NULL,
        src_ip TEXT NOT NULL,
        src_port INTEGER,
        dst_ip TEXT NOT NULL,
        dst_port INTEGER,
        proto TEXT,
        signature_id INTEGER NOT NULL,
        signature TEXT NOT NULL,
        category TEXT,
        source_severity INTEGER,
        http_method TEXT,
        http_url TEXT,
        http_status INTEGER,
        user_agent TEXT,
        payload_excerpt TEXT,           -- maks PAYLOAD_MAX_CHARS
        raw_json TEXT NOT NULL,         -- event EVE asli
        group_id INTEGER REFERENCES alert_groups(id) ON DELETE SET NULL,
        created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
    )
    """)

    # Indeks
    conn.execute("CREATE INDEX IF NOT EXISTS idx_alerts_group ON alerts(group_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_alerts_ts ON alerts(ts)")

    # Tabel alert_groups (akan dibuat oleh grouping module)
    conn.execute("""
    CREATE TABLE IF NOT EXISTS alert_groups (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        group_key TEXT NOT NULL,
        signature_id INTEGER NOT NULL,
        signature TEXT NOT NULL,
        category TEXT,
        source_severity INTEGER,
        src_ip TEXT NOT NULL,
        dst_ip TEXT NOT NULL,
        dst_ports TEXT,                       -- JSON array
        first_ts TEXT NOT NULL,
        last_ts TEXT NOT NULL,
        alert_count INTEGER NOT NULL DEFAULT 1,
        representative_alert_id INTEGER,
        created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
    )
    """)

    conn.execute("CREATE INDEX IF NOT EXISTS idx_groups_key ON alert_groups(group_key, last_ts)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_groups_src ON alert_groups(src_ip, first_ts)")

    conn.commit()
    conn.close()


def main():
    """CLI entry point untuk ingest."""
    parser = argparse.ArgumentParser(description="SOC Assistant - Ingest EVE JSON")
    parser.add_argument("file", help="Path ke file EVE JSON")
    parser.add_argument("--db", default=None, help="Path ke database SQLite (default: dari .env)")
    args = parser.parse_args()

    ingest_file(args.file, args.db)


if __name__ == "__main__":
    main()