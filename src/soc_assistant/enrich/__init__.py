"""Enrichment: membangun TriageContext dari grup alert.

Konteks tambahan (peran aset, layanan, korelasi) hanya disertakan ketika
``ENRICHMENT=on``. Mode ``off`` benar-benar menghilangkan field tersebut
sehingga eksperimen ablasi E2 valid.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Optional

import yaml

from soc_assistant.config import settings


def _load_yaml(path) -> dict[str, Any]:
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = yaml.safe_load(handle) or {}
    except (OSError, yaml.YAMLError):
        return {}
    return data if isinstance(data, dict) else {}


def load_assets(path: Optional[str] = None) -> dict[str, dict[str, Any]]:
    """Muat inventaris aset dari ``config/assets.yaml``."""
    data = _load_yaml(settings.resolved_path(path or settings.ASSETS_PATH))
    assets = data.get("assets") or {}
    return {
        str(ip): value
        for ip, value in assets.items()
        if isinstance(value, dict)
    }


def load_services(path: Optional[str] = None) -> dict[int, str]:
    """Muat peta port -> layanan dari file konfigurasi yang sama."""
    data = _load_yaml(settings.resolved_path(path or settings.ASSETS_PATH))
    services = data.get("services") or {}
    result: dict[int, str] = {}
    for port, name in services.items():
        try:
            result[int(port)] = str(name)
        except (TypeError, ValueError):
            continue
    return result


def get_dst_service(
    dst_port: Optional[int], port_map: Optional[dict[int, str]] = None
) -> str:
    """Peta port ke nama layanan."""
    mapping = load_services() if port_map is None else port_map
    if dst_port is None:
        return ""
    return mapping.get(int(dst_port), "")


def get_dst_criticality(
    ip: str, assets: Optional[dict[str, dict[str, Any]]] = None
) -> str:
    inventory = load_assets() if assets is None else assets
    return str(inventory.get(ip, {}).get("criticality", "low"))


def get_dst_role(ip: str, assets: Optional[dict[str, dict[str, Any]]] = None) -> str:
    inventory = load_assets() if assets is None else assets
    return str(inventory.get(ip, {}).get("role", "unknown"))


def _parse_ts(value: Any) -> Optional[datetime]:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        return None


def build_triage_context(
    alerts: list[dict[str, Any]],
    assets: Optional[dict[str, dict[str, Any]]] = None,
    enrichment: str = "on",
    *,
    first_ts: Optional[str] = None,
    last_ts: Optional[str] = None,
    related_signatures: Optional[list[str]] = None,
    signature_id: Optional[int] = None,
) -> dict[str, Any]:
    """Bangun konteks triase untuk satu grup alert."""
    if not alerts:
        return {}

    inventory = load_assets() if assets is None else assets
    representative = alerts[0]

    timestamps = [_parse_ts(a.get("ts")) for a in alerts]
    timestamps = [t for t in timestamps if t is not None]
    start = _parse_ts(first_ts) or (min(timestamps) if timestamps else None)
    end = _parse_ts(last_ts) or (max(timestamps) if timestamps else None)
    duration = int((end - start).total_seconds()) if start and end else 0

    dst_ports = sorted(
        {int(a["dst_port"]) for a in alerts if a.get("dst_port") is not None}
    )

    http_alert = next(
        (a for a in alerts if a.get("http_method") or a.get("http_url")), {}
    )
    payload_alert = next(
        (a for a in alerts if a.get("payload_excerpt")), representative
    )

    context: dict[str, Any] = {
        "signature": representative.get("signature", ""),
        "signature_id": (
            signature_id
            if signature_id is not None
            else representative.get("signature_id", 0)
        ),
        "category": representative.get("category", ""),
        "source_severity": representative.get("source_severity"),
        "alert_count": len(alerts),
        "duration_seconds": duration,
        "src_ip": representative.get("src_ip", ""),
        "dst_ip": representative.get("dst_ip", ""),
        "dst_ports": dst_ports,
        "http_method": http_alert.get("http_method", ""),
        "http_url": http_alert.get("http_url", ""),
        "http_status": http_alert.get("http_status"),
        "user_agent": http_alert.get("user_agent", ""),
        "payload_excerpt": payload_alert.get("payload_excerpt", ""),
        "enrichment": enrichment,
    }

    if enrichment == "on":
        context.update(
            {
                "src_role": get_dst_role(context["src_ip"], inventory),
                "dst_role": get_dst_role(context["dst_ip"], inventory),
                "dst_criticality": get_dst_criticality(context["dst_ip"], inventory),
                "dst_service": ", ".join(
                    sorted(
                        {
                            service
                            for port in dst_ports
                            if (service := get_dst_service(port))
                        }
                    )
                ),
                "related_signatures": list(related_signatures or []),
            }
        )

    return context


def build_context_from_group(
    conn,
    group_id: int,
    enrichment: str = "on",
    *,
    correlation_window_seconds: int = 600,
    assets: Optional[dict[str, dict[str, Any]]] = None,
) -> dict[str, Any]:
    """Bangun konteks dari database: grup + alert + korelasi 10 menit."""
    from soc_assistant.db import repo

    group = repo.get_group(conn, group_id)
    if group is None:
        raise ValueError(f"Group {group_id} tidak ditemukan")
    alerts = repo.get_group_alerts(conn, group_id)
    if not alerts:
        raise ValueError(f"Group {group_id} tidak memiliki alert")

    related: list[str] = []
    if enrichment == "on":
        start = _parse_ts(group["first_ts"])
        if start is not None:
            window_start = (
                start - timedelta(seconds=correlation_window_seconds)
            ).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
            rows = conn.execute(
                """SELECT DISTINCT signature FROM alerts
                   WHERE src_ip = ? AND ts >= ? AND ts < ?
                     AND signature != '' AND signature != ?""",
                (group["src_ip"], window_start, group["first_ts"], group["signature"]),
            ).fetchall()
            related = sorted({row["signature"] for row in rows})

    return build_triage_context(
        alerts,
        assets=assets,
        enrichment=enrichment,
        first_ts=group["first_ts"],
        last_ts=group["last_ts"],
        related_signatures=related,
        signature_id=group["signature_id"],
    )
