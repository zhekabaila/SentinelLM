"""Grouping alert menjadi unit triase berdasarkan kunci dan jendela waktu.

Kunci: ``(signature_id, src_ip, dst_ip)``.
Jendela: alert dengan kunci sama dan gap ke alert terakhir di grup
``<= GROUP_WINDOW_SECONDS`` masuk grup yang sama; gap lebih besar memulai
grup baru.
"""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime
from typing import Any, Iterable, Optional, Sequence

from soc_assistant.config import settings


def _parse_ts(value: Any) -> Optional[datetime]:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        return None


def group_window_check(
    ts1_str: str, ts2_str: str, window_seconds: Optional[int] = None
) -> bool:
    """True jika dua timestamp berada dalam satu jendela (gap <= window)."""
    window = settings.GROUP_WINDOW_SECONDS if window_seconds is None else window_seconds
    dt1, dt2 = _parse_ts(ts1_str), _parse_ts(ts2_str)
    if dt1 is None or dt2 is None:
        return False
    return abs((dt2 - dt1).total_seconds()) <= window


def group_alerts(
    alerts_data: Sequence[dict[str, Any]],
    window_seconds: Optional[int] = None,
) -> list[dict[str, Any]]:
    """Kelompokkan alert menjadi daftar grup (urut berdasarkan waktu)."""
    window = settings.GROUP_WINDOW_SECONDS if window_seconds is None else window_seconds
    ordered = sorted(
        alerts_data,
        key=lambda a: (a.get("ts") or "", a.get("event_id") or ""),
    )

    groups: list[dict[str, Any]] = []
    active: dict[tuple[Any, Any, Any], dict[str, Any]] = {}

    for alert in ordered:
        key = (
            alert.get("signature_id"),
            alert.get("src_ip"),
            alert.get("dst_ip"),
        )
        ts_dt = _parse_ts(alert.get("ts"))
        current = active.get(key)
        same_window = False
        if current is not None and ts_dt is not None and current["_last_dt"] is not None:
            same_window = (ts_dt - current["_last_dt"]).total_seconds() <= window

        if current is None or not same_window:
            current = {
                "group_key": f"{key[0]}|{key[1]}|{key[2]}",
                "signature_id": key[0] or 0,
                "signature": alert.get("signature") or "",
                "category": alert.get("category") or "",
                "source_severity": alert.get("source_severity"),
                "src_ip": key[1] or "",
                "dst_ip": key[2] or "",
                "dst_ports": [],
                "first_ts": alert.get("ts"),
                "last_ts": alert.get("ts"),
                "alert_count": 0,
                "representative_alert_id": alert.get("event_id"),
                "member_event_ids": [],
                "_last_dt": ts_dt,
            }
            groups.append(current)
            active[key] = current

        current["alert_count"] += 1
        current["member_event_ids"].append(alert.get("event_id"))
        if alert.get("dst_port") is not None and alert["dst_port"] not in current["dst_ports"]:
            current["dst_ports"].append(alert["dst_port"])
        if ts_dt is not None:
            if current["_last_dt"] is None or ts_dt >= current["_last_dt"]:
                current["_last_dt"] = ts_dt
                current["last_ts"] = alert.get("ts")
            if current["first_ts"] is None:
                current["first_ts"] = alert.get("ts")

    for group in groups:
        group.pop("_last_dt", None)
        group["dst_ports"] = sorted(group["dst_ports"])
    return groups


def grouping_alerts(alerts_data: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """Alias kompatibilitas untuk :func:`group_alerts`."""
    return group_alerts(alerts_data)


def assign_groups_to_alerts(
    alerts_data: Sequence[dict[str, Any]],
) -> dict[str, dict[str, str]]:
    """Map ``event_id`` -> ``group_key`` (termasuk identitas jendela)."""
    assignments: dict[str, dict[str, str]] = {}
    for group in group_alerts(alerts_data):
        window_key = f"{group['group_key']}@{group['first_ts']}"
        for event_id in group["member_event_ids"]:
            if event_id:
                assignments[event_id] = {"group_key_str": window_key}
    return assignments


def persist_groups(
    conn,
    window_seconds: Optional[int] = None,
    *,
    alerts: Optional[Iterable[dict[str, Any]]] = None,
) -> int:
    """Hitung ulang grup dari tabel ``alerts`` lalu simpan ke database.

    Idempotent: grup diidentifikasi oleh ``(group_key, first_ts)`` sehingga
    menjalankan fungsi ini berulang tidak menggandakan grup. Kembalikan jumlah
    grup.
    """
    if alerts is None:
        rows = conn.execute(
            """SELECT event_id, ts, src_ip, dst_ip, signature_id, signature,
                      category, source_severity, dst_port
               FROM alerts ORDER BY ts, id"""
        ).fetchall()
        alerts = [dict(row) for row in rows]
    else:
        alerts = list(alerts)

    groups = group_alerts(alerts, window_seconds)

    # Lepas assignment lama untuk alert yang diproses, lalu tetapkan ulang.
    conn.execute("UPDATE alerts SET group_id = NULL")
    for group in groups:
        conn.execute(
            """INSERT INTO alert_groups
               (group_key, signature_id, signature, category, source_severity,
                src_ip, dst_ip, dst_ports, first_ts, last_ts, alert_count,
                representative_alert_id)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(group_key, first_ts) DO UPDATE SET
                 signature = excluded.signature,
                 category = excluded.category,
                 source_severity = excluded.source_severity,
                 dst_ports = excluded.dst_ports,
                 last_ts = excluded.last_ts,
                 alert_count = excluded.alert_count,
                 representative_alert_id = COALESCE(
                     alert_groups.representative_alert_id,
                     excluded.representative_alert_id)""",
            (
                group["group_key"],
                group["signature_id"],
                group["signature"],
                group["category"],
                group["source_severity"],
                group["src_ip"],
                group["dst_ip"],
                json.dumps(group["dst_ports"]),
                group["first_ts"],
                group["last_ts"],
                group["alert_count"],
                group["representative_alert_id"],
            ),
        )
        row = conn.execute(
            "SELECT id FROM alert_groups WHERE group_key = ? AND first_ts = ?",
            (group["group_key"], group["first_ts"]),
        ).fetchone()
        group_id = row["id"]
        conn.executemany(
            "UPDATE alerts SET group_id = ? WHERE event_id = ?",
            [(group_id, event_id) for event_id in group["member_event_ids"]],
        )

    # Bersihkan grup yatim yang tidak lagi memiliki alert/label/hasil triase.
    conn.execute(
        """DELETE FROM alert_groups
           WHERE id NOT IN (SELECT DISTINCT group_id FROM alerts WHERE group_id IS NOT NULL)
             AND id NOT IN (SELECT group_id FROM labels)
             AND id NOT IN (SELECT group_id FROM triage_results)"""
    )
    conn.commit()
    return len(groups)
