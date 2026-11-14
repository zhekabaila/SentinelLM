"""Ingest file EVE JSON (array, single object, atau JSONL) ke database."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Iterable, Optional, Union

from soc_assistant.config import settings
from soc_assistant.db.schema import get_connection, init_db
from soc_assistant.normalize import normalize_alert

PathLike = Union[str, Path]


def read_eve_events(path: PathLike) -> list[dict[str, Any]]:
    """Baca event dari file JSON array, objek tunggal, atau JSONL."""
    text = Path(path).read_text(encoding="utf-8").strip()
    if not text:
        return []
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        events: list[dict[str, Any]] = []
        for line_no, line in enumerate(text.splitlines(), start=1):
            line = line.strip()
            if not line:
                continue
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise ValueError(f"Baris JSONL tidak valid ({line_no}): {exc}") from exc
        return events
    if isinstance(data, list):
        return data
    return [data]


def ingest_events(
    conn,
    events: Iterable[dict[str, Any]],
) -> dict[str, int]:
    """Simpan event ternormalisasi ke tabel alerts (idempotent)."""
    stats = {"ingested": 0, "duplicates": 0, "skipped": 0, "invalid": 0}
    for raw_event in events:
        normalized = normalize_alert(raw_event)
        if normalized is None:
            stats["skipped"] += 1
            continue
        if not normalized["ts"] or not normalized["src_ip"] or not normalized["dst_ip"]:
            stats["invalid"] += 1
            continue
        cur = conn.execute(
            """INSERT OR IGNORE INTO alerts
               (event_id, source, ts, src_ip, src_port, dst_ip, dst_port,
                proto, signature_id, signature, category, source_severity,
                http_method, http_url, http_status, user_agent,
                payload_excerpt, raw_json, group_id)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL)""",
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
        if cur.rowcount == 1:
            stats["ingested"] += 1
        else:
            stats["duplicates"] += 1
    conn.commit()
    return stats


def ingest_file(
    eve_file_path: PathLike,
    db_path: Optional[PathLike] = None,
    *,
    auto_init: bool = True,
) -> dict[str, int]:
    """Ingest satu file EVE. Kembalikan statistik."""
    path = Path(eve_file_path)
    if not path.exists():
        raise FileNotFoundError(f"File EVE tidak ditemukan: {path}")

    if auto_init:
        init_db(db_path)

    events = read_eve_events(path)
    conn = get_connection(db_path)
    try:
        return ingest_events(conn, events)
    finally:
        conn.close()


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="SOC Assistant - Ingest EVE JSON")
    parser.add_argument("file", help="Path ke file EVE JSON/JSONL")
    parser.add_argument("--db", default=None, help="Path database SQLite (default .env)")
    args = parser.parse_args(argv)
    stats = ingest_file(args.file, args.db)
    print(
        f"Di-ingest: {stats['ingested']} baru, {stats['duplicates']} duplikat, "
        f"{stats['skipped']} bukan alert, {stats['invalid']} invalid"
    )
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
