"""Normalisasi event EVE Suricata ke skema internal `alerts`.

Satu implementasi kanonik; modul `ingest` mengimpor dari sini.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any, Optional

from soc_assistant.config import settings


def sha1_deterministik(
    timestamp: str,
    flow_id: Any,
    signature_id: Any,
    src: str,
    dst: str,
) -> str:
    """Hasilkan event_id deterministik (idempotent)."""
    data = f"{timestamp}{flow_id}{signature_id}{src}{dst}"
    return hashlib.sha1(data.encode("utf-8")).hexdigest()


def _as_int(value: Any) -> Optional[int]:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def normalize_alert(raw_event: dict[str, Any]) -> Optional[dict[str, Any]]:
    """Normalisasi satu event EVE.

    Field signature/category/severity dibaca dari objek `alert` (format EVE
    asli) dengan fallback ke level atas (format sample lama).
    """
    if not raw_event or raw_event.get("event_type") != "alert":
        return None

    ts_raw = raw_event.get("timestamp") or ""
    try:
        dt = datetime.fromisoformat(str(ts_raw).replace("Z", "+00:00"))
        ts = dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
    except (ValueError, AttributeError):
        ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"

    src_ip = raw_event.get("src_ip") or raw_event.get("srcip") or ""
    dst_ip = raw_event.get("dest_ip") or raw_event.get("dst_ip") or raw_event.get("destip") or ""
    src_port = _as_int(raw_event.get("src_port"))
    dst_port = _as_int(raw_event.get("dest_port") or raw_event.get("dst_port"))
    proto = raw_event.get("proto") or ""

    alert = raw_event.get("alert") or {}
    signature_id = _as_int(alert.get("signature_id", raw_event.get("signature_id"))) or 0
    signature = alert.get("signature") or raw_event.get("signature") or ""
    category = alert.get("category") or raw_event.get("category") or ""
    # Simpan integer asli Suricata (1=tinggi, 2=sedang, 3=rendah).
    source_severity = _as_int(alert.get("severity", raw_event.get("source_severity")))

    http = raw_event.get("http") or {}
    http_method = http.get("http_method") or http.get("method") or ""
    http_url = http.get("url") or http.get("uri") or ""
    http_status = _as_int(http.get("status"))
    user_agent = http.get("http_user_agent") or http.get("user_agent") or ""

    payload_printable = raw_event.get("payload_printable") or ""
    max_chars = int(settings.PAYLOAD_MAX_CHARS)
    payload_excerpt = str(payload_printable)[:max_chars]

    flow_id = raw_event.get("flow_id")
    if not flow_id:
        flow_id = f"{src_ip}:{src_port}->{dst_ip}:{dst_port}"

    event_id = sha1_deterministik(ts, flow_id, signature_id, src_ip, dst_ip)

    return {
        "event_id": event_id,
        "source": "suricata",
        "ts": ts,
        "src_ip": src_ip,
        "src_port": src_port,
        "dst_ip": dst_ip,
        "dst_port": dst_port,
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
