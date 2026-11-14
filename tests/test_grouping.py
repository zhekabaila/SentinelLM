"""Test grouping dan persistensi grup."""

from __future__ import annotations

import json
from datetime import timedelta

from helpers import BASE_TS, make_event
from soc_assistant.grouping import (
    assign_groups_to_alerts,
    group_alerts,
    group_window_check,
    persist_groups,
)
from soc_assistant.ingest import ingest_events


def test_group_window_check_boundary():
    assert group_window_check("2026-11-20T08:00:00Z", "2026-11-20T08:00:59Z", 60)
    assert group_window_check("2026-11-20T08:00:00Z", "2026-11-20T08:01:00Z", 60)
    assert not group_window_check("2026-11-20T08:00:00Z", "2026-11-20T08:01:01Z", 60)


def test_group_alerts_splits_on_window_gap():
    events = [
        make_event(ts=BASE_TS, flow_id=1),
        make_event(ts=BASE_TS + timedelta(seconds=30), flow_id=2),
        make_event(ts=BASE_TS + timedelta(seconds=120), flow_id=3),
    ]
    normalized = [
        {
            "event_id": str(index),
            "ts": event["timestamp"],
            "src_ip": event["src_ip"],
            "dst_ip": event["dest_ip"],
            "signature_id": event["alert"]["signature_id"],
            "signature": event["alert"]["signature"],
            "category": event["alert"]["category"],
            "source_severity": event["alert"]["severity"],
            "dst_port": event["dest_port"],
        }
        for index, event in enumerate(events)
    ]
    groups = group_alerts(normalized, window_seconds=60)
    assert len(groups) == 2
    assert groups[0]["alert_count"] == 2
    assert groups[1]["alert_count"] == 1


def test_group_key_includes_signature_and_ips():
    events = [
        make_event(flow_id=1),
        make_event(flow_id=2, src_ip="172.28.0.11"),
        make_event(flow_id=3, signature_id=1345678),
    ]
    normalized = [
        {
            "event_id": str(index),
            "ts": event["timestamp"],
            "src_ip": event["src_ip"],
            "dst_ip": event["dest_ip"],
            "signature_id": event["alert"]["signature_id"],
            "signature": event["alert"]["signature"],
            "category": event["alert"]["category"],
            "source_severity": event["alert"]["severity"],
            "dst_port": event["dest_port"],
        }
        for index, event in enumerate(events)
    ]
    assert len(group_alerts(normalized)) == 3


def test_assign_groups_to_alerts_returns_window_key():
    alert = {
        "event_id": "e1",
        "ts": "2026-11-20T08:00:00.000Z",
        "src_ip": "172.28.0.10",
        "dst_ip": "172.28.0.20",
        "signature_id": 1,
        "signature": "sig",
        "category": "cat",
        "source_severity": 2,
        "dst_port": 80,
    }
    assignment = assign_groups_to_alerts([alert])
    assert assignment["e1"]["group_key_str"].startswith("1|172.28.0.10|172.28.0.20@")


def test_persist_groups_is_idempotent(conn):
    ingest_events(
        conn,
        [
            make_event(flow_id=1),
            make_event(ts=BASE_TS + timedelta(seconds=20), flow_id=2),
        ],
    )
    first = persist_groups(conn)
    second = persist_groups(conn)
    assert first == second == 1
    assert conn.execute("SELECT COUNT(*) FROM alert_groups").fetchone()[0] == 1
    assigned = conn.execute(
        "SELECT COUNT(*) FROM alerts WHERE group_id IS NOT NULL"
    ).fetchone()[0]
    assert assigned == 2
    group = conn.execute("SELECT * FROM alert_groups").fetchone()
    assert json.loads(group["dst_ports"]) == [80]
    assert group["alert_count"] == 2


def test_persist_groups_removes_stale_empty_groups(conn):
    conn.execute(
        """INSERT INTO alert_groups
           (group_key, signature_id, signature, src_ip, dst_ip, first_ts, last_ts)
           VALUES ('stale', 1, 'old', '1.1.1.1', '2.2.2.2',
                   '2026-11-20T00:00:00Z', '2026-11-20T00:00:01Z')"""
    )
    conn.commit()
    ingest_events(conn, [make_event(flow_id=1)])
    persist_groups(conn)
    keys = {row["group_key"] for row in conn.execute("SELECT group_key FROM alert_groups")}
    assert "stale" not in keys
