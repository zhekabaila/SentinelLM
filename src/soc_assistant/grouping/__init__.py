"""Grouping module - Mengelompokkan alert berdasarkan kunci grup.

Kunci grup: (signature_id, src_ip, dst_ip).
Jendela: alert dengan kunci sama dan jarak antar alert ≤ GROUP_WINDOW_SECONDS
(default 60) masuk grup yang sama.

Simpan: count, first_ts, last_ts, dst_ports (set), representative_alert_id (alert pertama).
"""

import json
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from soc_assistant.config import settings

GROUP_WINDOW_SECONDS = getattr(settings, 'GROUP_WINDOW_SECONDS', 60)


def grouping_alerts(alerts_data):
    """Mengelompokkan alert berdasarkan kunci grup.

    Args:
        alerts_data: List of normalized alert dictionaries dari normalize module.

    Returns:
        Dict berisi:
        - groups: Dict group_key -> group info dict
    """
    # Kelompokkan berdasarkan kunci (signature_id, src_ip, dst_ip)
    groups = defaultdict(lambda: {
        "count": 0,
        "first_ts": None,
        "last_ts": None,
        "dst_ports": set(),
        "representative_alert_id": None,
        "signatures": set(),
    })

    for alert in alerts_data:
        key = (alert.get("signature_id"), alert.get("src_ip"), alert.get("dst_ip"))
        group = groups[key]

        # Update count
        group["count"] += 1

        # Update first_ts dan last_ts
        ts_str = alert.get("ts", "")
        try:
            ts_dt = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
            if group["first_ts"] is None or ts_dt < group["first_ts"]:
                group["first_ts"] = ts_dt
            if group["last_ts"] is None or ts_dt > group["last_ts"]:
                group["last_ts"] = ts_dt
        except (ValueError, AttributeError):
            pass

        # Update dst_ports (set)
        dst_port = alert.get("dst_port")
        if dst_port is not None:
            group["dst_ports"].add(dst_port)

        # Update representative_alert_id (alert pertama yang masuk)
        if group["representative_alert_id"] is None:
            group["representative_alert_id"] = alert.get("event_id")

        # Tambah signature ke set
        sig_id = alert.get("signature_id")
        if sig_id is not None:
            group["signatures"].add(sig_id)

    # Konversi ke output format
    result = {}
    for key, group in groups.items():
        # Konversi dst_ports set ke JSON-serializable list
        dst_ports_list = sorted(list(group["dst_ports"]))

        # Konversi datetime ke ISO8601 string
        first_ts_str = group["first_ts"].strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z" if group["first_ts"] else None
        last_ts_str = group["last_ts"].strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z" if group["last_ts"] else None

        result[key] = {
            "count": group["count"],
            "first_ts": first_ts_str,
            "last_ts": last_ts_str,
            "dst_ports": dst_ports_list,
            "representative_alert_id": group["representative_alert_id"],
            "signatures": sorted(list(group["signatures"])),
            "src_ip": key[1] if len(key) > 1 else "",
            "dst_ip": key[2] if len(key) > 2 else "",
            "signature_id": key[0],
        }

    return result


def assign_groups_to_alerts(alerts_data):
    """Menugaskan setiap alert ke grup yang sudah ada atau baru.

    Args:
        alerts_data: List of normalized alert dictionaries.

    Returns:
        Dict mapping event_id -> dict with group_key_str key.
    """
    # Dapatkan grup dari fungsi grouping
    groups_dict = grouping_alerts(alerts_data)

    # Buat mapping event_id -> dict with group_key_str
    group_assignments = {}

    for alert in alerts_data:
        key = (alert.get("signature_id"), alert.get("src_ip"), alert.get("dst_ip"))
        if key in groups_dict:
            # Gunakan group key dari grouping result
            group_key = key
            group_key_str = f"{group_key[0]}|{group_key[1]}|{group_key[2]}"
        else:
            # Grup baru - buat group_key string
            group_key_str = f"{alert.get('signature_id', 0)}|{alert.get('src_ip', '')}|{alert.get('dst_ip', '')}"

        group_assignments[alert.get("event_id")] = {
            "group_key_str": group_key_str
        }

    return group_assignments


def group_window_check(ts1_str, ts2_str, window_seconds=GROUP_WINDOW_SECONDS):
    """Cek apakah dua timestamp berada dalam jendela waktu yang sama.

    Args:
        ts1_str: String timestamp pertama (ISO8601 UTC)
        ts2_str: String timestamp kedua (ISO8601 UTC)
        window_seconds: Jendela detik (default dari settings GROUP_WINDOW_SECONDS)

    Returns:
        True jika kedua alert boleh dimasukkan ke grup yang sama (strict: < window_seconds).
    """
    try:
        dt1 = datetime.fromisoformat(ts1_str.replace("Z", "+00:00"))
        dt2 = datetime.fromisoformat(ts2_str.replace("Z", "+00:00"))
        diff = abs((dt2 - dt1).total_seconds())
        return diff < window_seconds
    except (ValueError, AttributeError):
        return False