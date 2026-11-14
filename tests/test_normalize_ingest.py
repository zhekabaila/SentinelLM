"""Test normalisasi EVE dan ingest."""

from __future__ import annotations

import json

from helpers import make_event
from soc_assistant.ingest import ingest_events, ingest_file, read_eve_events
from soc_assistant.normalize import normalize_alert, sha1_deterministik


def test_sha1_deterministik_stabil():
    args = ("2026-11-20T08:15:00.123Z", 123, 2024311, "a", "b")
    assert sha1_deterministik(*args) == sha1_deterministik(*args)
    assert len(sha1_deterministik(*args)) == 40


def test_normalize_nested_alert_fields():
    event = make_event()
    result = normalize_alert(event)
    assert result is not None
    assert result["signature_id"] == 2024311
    assert result["signature"].startswith("ET INFO")
    assert result["category"] == "attempted-recon"
    assert result["source_severity"] == 2
    assert result["ts"] == "2026-11-20T08:00:00.000Z"
    assert result["http_method"] == "GET"
    assert json.loads(result["raw_json"])["alert"]["signature_id"] == 2024311


def test_normalize_rejects_non_alert():
    assert normalize_alert({"event_type": "flow"}) is None
    assert normalize_alert({}) is None


def test_normalize_payload_truncated(monkeypatch):
    from soc_assistant.config import settings

    monkeypatch.setattr(settings, "PAYLOAD_MAX_CHARS", 10)
    result = normalize_alert(make_event(payload="x" * 100))
    assert result is not None
    assert result["payload_excerpt"] == "x" * 10


def test_normalize_fallback_top_level_fields():
    event = {
        "timestamp": "2026-11-20T08:00:00Z",
        "event_type": "alert",
        "src_ip": "1.2.3.4",
        "dest_ip": "5.6.7.8",
        "signature_id": 99,
        "signature": "legacy signature",
        "category": "legacy",
        "source_severity": 1,
    }
    result = normalize_alert(event)
    assert result is not None
    assert result["signature_id"] == 99
    assert result["source_severity"] == 1


def test_ingest_events_idempotent(conn):
    events = [make_event(flow_id=1), make_event(flow_id=2)]
    first = ingest_events(conn, events)
    second = ingest_events(conn, events)
    assert first["ingested"] == 2
    assert second["ingested"] == 0
    assert second["duplicates"] == 2
    assert conn.execute("SELECT COUNT(*) FROM alerts").fetchone()[0] == 2


def test_ingest_file_jsonl_and_array(tmp_path, db_path):
    array_path = tmp_path / "eve_array.json"
    array_path.write_text(json.dumps([make_event(flow_id=10)]), encoding="utf-8")
    jsonl_path = tmp_path / "eve.jsonl"
    jsonl_path.write_text(
        json.dumps(make_event(flow_id=11)) + "\n" + json.dumps(make_event(flow_id=12)) + "\n",
        encoding="utf-8",
    )
    assert len(read_eve_events(array_path)) == 1
    assert len(read_eve_events(jsonl_path)) == 2

    stats = ingest_file(array_path, db_path)
    assert stats["ingested"] == 1
    stats = ingest_file(jsonl_path, db_path)
    assert stats["ingested"] == 2


def test_ingest_skips_non_alert(conn):
    stats = ingest_events(conn, [{"event_type": "dns"}, make_event()])
    assert stats["skipped"] == 1
    assert stats["ingested"] == 1
