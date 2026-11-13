"""Normalize module - Memetakan field EVE ke skema internal database.

Memetakan field EVE ke skema internal (lihat DATABASE.md tabel `alerts`):
- timestamp→ts (UTC ISO8601)
- src_ip, src_port
- dest_ip→dst_ip, dest_port→dst_port
- proto
- alert.signature_id
- alert.signature
- alert.category
- alert.severity→source_severity
- http.*
- payload_printable→payload_excerpt (dipotong 500 karakter)
"""

import json
import hashlib
from datetime import datetime, timezone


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
        "raw_json": json.dumps(raw_event, ensure_ascii=False),
    }