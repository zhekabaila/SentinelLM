"""Enrichment module - Membangun objek TriageContext untuk satu grup.

Membangun objek TriageContext untuk satu grup sesuai ARCHITECTURE.md bagian 2.4:
- signature, category, source_severity, reference dari alert + metadata rule
- count, duration_seconds, dst_ports dari grup
- src_role, dst_role, dst_criticality dari config/assets.yaml
- dst_service peta port→layanan (80/http, 22/ssh, dst.)
- related_signatures signature lain dari src_ip yang sama dalam 10 menit terakhir (korelasi)
- http_method, http_url, http_status, user_agent field http EVE bila ada
- payload_excerpt payload, maksimal 500 karakter, **tidak tepercaya**
- Enrichment harus bisa dimatikan lewat flag (ENRICHMENT=off) untuk eksperimen ablasi
"""

import json
from datetime import datetime, timezone, timedelta

from soc_assistant.config import settings


def get_dst_service(dst_port, port_map=None):
    """Peta port ke layanan."""
    if port_map is None:
        port_map = {
            80: "http",
            443: "https",
            22: "ssh",
            21: "ftp",
            25: "smtp",
            53: "dns",
            389: "ldap",
            110: "pop3",
            143: "imap",
            993: "imaps",
            995: "pop3s",
            25565: "minecraft",
        }
    return port_map.get(dst_port, "")


def get_dst_criticality(ip, assets=None):
    """Dapatkan kritikalitas dari asset inventory."""
    if assets is None:
        assets = {}
    return assets.get(ip, {}).get("criticality", "low")


def get_dst_role(ip, assets=None):
    """Dapatkan peran dari asset inventory."""
    if assets is None:
        assets = {}
    return assets.get(ip, {}).get("role", "unknown")


def build_triage_context(alerts, assets=None, enrichment="on"):
    """
    Membangun objek TriageContext untuk satu grup alert.

    Args:
        alerts: List of normalized alert dictionaries
        assets: Dict asset inventory {ip: {role, criticality}}
        enrichment: "on" atau "off" (untuk eksperimen ablasi)

    Returns:
        Dict berisi TriageContext fields
    """
    if assets is None:
        assets = {}

    if not alerts:
        return {}

    # Ambil alert pertama sebagai representative
    representative = alerts[0]

    # Ambil field dari alert pertama
    context = {
        "signature": representative.get("signature", ""),
        "category": representative.get("category", ""),
        "source_severity": representative.get("source_severity", 0),
        "alert_count": len(alerts),
        "duration_seconds": 0,  # Akan dihitung dari first/last ts
        "src_ip": representative.get("src_ip", ""),
        "src_role": "unknown",  # Akan diisi dari assets
        "dst_ip": representative.get("dst_ip", ""),
        "dst_ports": [],  # Akan diisi dari semua alert dalam grup
        "dst_role": "unknown",
        "dst_criticality": "low",
        "dst_service": "",
        "http_method": "",
        "http_url": "",
        "http_status": 0,
        "user_agent": "",
        "related_signatures": [],  # Akan diisi dari korelasi
        "payload_excerpt": "",
    }

    # Hitung duration_seconds dari first dan last ts
    first_ts = representative.get("first_ts", "")
    last_ts = representative.get("last_ts", "")
    if first_ts and last_ts:
        try:
            dt_first = datetime.fromisoformat(first_ts.replace("Z", "+00:00"))
            dt_last = datetime.fromisoformat(last_ts.replace("Z", "+00:00"))
            context["duration_seconds"] = abs((dt_last - dt_first).total_seconds())
        except (ValueError, AttributeError):
            context["duration_seconds"] = 0

    # Ambil dst_ports dari semua alert dalam grup
    dst_ports_set = set()
    for alert in alerts:
        port = alert.get("dst_port")
        if port is not None:
            dst_ports_set.add(port)
    context["dst_ports"] = sorted(list(dst_ports_set))

    # Dapatkan dst_role dan dst_criticality dari assets
    if context["dst_ip"] in assets:
        ctx_assets = assets[context["dst_ip"]]
        context["dst_role"] = ctx_assets.get("role", "unknown")
        context["dst_criticality"] = ctx_assets.get("criticality", "low")

    # Dapatkan dst_service dari port map
    dst_service_list = []
    for port in context["dst_ports"]:
        service = get_dst_service(port)
        if service:
            dst_service_list.append(service)
    context["dst_service"] = ", ".join(dst_service_list) if dst_service_list else ""

    # Ambil field http dari alert pertama (field http di-top level, sesuai normalize module)
    for alert in alerts:
        if alert.get("http_method") and alert.get("http_url"):
            context["http_method"] = alert.get("http_method")
            context["http_url"] = alert.get("http_url")
            context["http_status"] = alert.get("http_status", 0)
            context["user_agent"] = alert.get("user_agent", "")
            break

    # Ambil payload_excerpt dari alert pertama (dipotong 500 karakter)
    for alert in alerts:
        pe = alert.get("payload_excerpt", "")
        if pe:
            context["payload_excerpt"] = pe[:500]
            break

    # Dapatkan related_signatures dari src_ip dalam 10 menit terakhir
    # (Implementasi sederhana: ambil signature_id unik dari alerts)
    sig_ids = set()
    for alert in alerts:
        sig_id = alert.get("signature_id")
        if sig_id is not None:
            sig_ids.add(str(sig_id))
    context["related_signatures"] = sig_ids

    # Set enrichment flag
    context["enrichment"] = enrichment

    return context