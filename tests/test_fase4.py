"""Test untuk Fase 4 modul: API, Dashboard, Enrichment."""

import json
import os
import sys
import tempfile

# Add project root to path
sys.path.insert(0, "/Users/zhekabaila/SentinelLM")

from soc_assistant.enrich import build_triage_context, get_dst_service, get_dst_criticality, get_dst_role
from soc_assistant.eval import compute_metrics, evaluate_split
from soc_assistant.triage.schema import TriageOutput


def test_get_dst_service():
    """Test peta port ke layanan."""
    assert get_dst_service(80) == "http"
    assert get_dst_service(443) == "https"
    assert get_dst_service(22) == "ssh"
    assert get_dst_service(21) == "ftp"
    assert get_dst_service(25) == "smtp"
    assert get_dst_service(53) == "dns"
    assert get_dst_service(9999) == ""  # Port tidak dikenal
    print("✓ test_get_dst_service lolos")


def test_get_dst_criticality():
    """Test dapatkan kritikalitas dari asset inventory."""
    assets = {
        "172.28.0.20": {"role": "web-server", "criticality": "high"},
        "172.28.0.10": {"role": "workstation", "criticality": "low"},
    }
    
    assert get_dst_criticality("172.28.0.20", assets) == "high"
    assert get_dst_criticality("172.28.0.10", assets) == "low"
    assert get_dst_criticality("192.168.1.1", assets) == "low"  # IP tidak dalam assets
    print("✓ test_get_dst_criticality lolos")


def test_get_dst_role():
    """Test dapatkan peran dari asset inventory."""
    assets = {
        "172.28.0.20": {"role": "web-server"},
        "172.28.0.10": {"role": "workstation"},
    }
    
    assert get_dst_role("172.28.0.20", assets) == "web-server"
    assert get_dst_role("172.28.0.10", assets) == "workstation"
    assert get_dst_role("192.168.1.1", assets) == "unknown"  # IP tidak dalam assets
    print("✓ test_get_dst_role lolos")


def test_build_triage_context():
    """Test pembangunan TriageContext."""
    alerts = [
        {
            "event_id": "evt-001",
            "signature_id": 2024311,
            "src_ip": "172.28.0.10",
            "dst_ip": "172.28.0.20",
            "signature": "ET INFO SQL Injection",
            "category": "attempted-recon",
            "source_severity": 2,
            "ts": "2026-11-20T08:15:00.123Z",
            "proto": "tcp",
            "dst_port": 80,
            "payload_excerpt": "id=' UNION SELECT NULL--",
            "http_method": "GET",
            "http_url": "/dvwa/vulnerability.php",
            "http_status": 200,
            "user_agent": "sqlmap/1.0",
        },
        {
            "event_id": "evt-002",
            "signature_id": 2024311,
            "src_ip": "172.28.0.10",
            "dst_ip": "172.28.0.20",
            "signature": "ET INFO SQL Injection",
            "category": "attempted-recon",
            "source_severity": 2,
            "ts": "2026-11-20T08:15:10.456Z",
            "proto": "tcp",
            "dst_port": 80,
            "payload_excerpt": "id=' UNION SELECT NULL--",
            "http_method": "GET",
            "http_url": "/dvwa/vulnerability.php",
            "http_status": 200,
            "user_agent": "sqlmap/1.0",
        },
    ]

    assets = {
        "172.28.0.20": {"role": "web-server", "criticality": "high"},
    }

    context = build_triage_context(alerts, assets, "on")

    # Cek field-field utama
    assert context["signature"] == "ET INFO SQL Injection"
    assert context["category"] == "attempted-recon"
    assert context["source_severity"] == 2
    assert context["alert_count"] == 2
    assert context["dst_ip"] == "172.28.0.20"
    assert context["dst_ports"] == [80]
    assert context["dst_criticality"] == "high"
    assert context["dst_role"] == "web-server"
    assert context["dst_service"] == "http"
    assert context["http_method"] == "GET"
    assert context["http_url"] == "/dvwa/vulnerability.php"
    assert context["http_status"] == 200
    assert context["user_agent"] == "sqlmap/1.0"
    assert context["enrichment"] == "on"
    print("✓ test_build_triage_context lolos")


def test_build_triage_context_enrichment_off():
    """Test pembangunan TriageContext dengan enrichment off."""
    alerts = [
        {
            "event_id": "evt-001",
            "signature_id": 2024311,
            "src_ip": "172.28.0.10",
            "dst_ip": "172.28.0.20",
            "signature": "ET INFO SQL Injection",
            "category": "attempted-recon",
            "source_severity": 2,
            "ts": "2026-11-20T08:15:00.123Z",
            "proto": "tcp",
            "dst_port": 80,
            "http_method": "GET",
            "http_url": "/dvwa/vulnerability.php",
            "http_status": 200,
            "user_agent": "sqlmap/1.0",
        },
    ]

    context = build_triage_context(alerts, assets=None, enrichment="off")
    assert context["enrichment"] == "off"
    print("✓ test_build_triage_context_enrichment_off lolos")


def test_compute_metrics():
    """Test komputasi metrik evaluasi."""
    triage_results = [
        {
            "group_id": 1,
            "verdict": "true_positive",
            "severity": "high",
            "attack_category": "web_sqli",
            "confidence": 0.9,
        },
        {
            "group_id": 2,
            "verdict": "false_positive",
            "severity": "info",
            "attack_category": "benign",
            "confidence": 0.8,
        },
    ]
    
    labels = [
        {
            "group_id": 1,
            "gt_is_attack": 1,
            "gt_attack_type": "web_sqli",
            "gt_severity": "high",
        },
        {
            "group_id": 2,
            "gt_is_attack": 0,
            "gt_attack_type": "benign",
            "gt_severity": "info",
        },
    ]
    
    metrics = compute_metrics(triage_results, labels, "dev")
    
    assert "f1_binary" in metrics
    assert "recall_binary" in metrics
    assert "precision_binary" in metrics
    assert "macro_f1" in metrics
    print("✓ test_compute_metrics lolos")


def test_evaluate_split():
    """Test evaluate_split fungsi."""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
        json.dump([{"group_id": 1, "verdict": "true_positive", "severity": "high"}], f)
        triage_path = f.name
    
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
        json.dump([{"group_id": 1, "gt_is_attack": 1, "gt_attack_type": "web_sqli", "gt_severity": "high"}], f)
        labels_path = f.name
    
    try:
        metrics = evaluate_split(triage_path, labels_path, "dev")
        assert "split" in metrics
        assert metrics["split"] == "dev"
        print("✓ test_evaluate_split lolos")
    finally:
        os.unlink(triage_path)
        os.unlink(labels_path)


if __name__ == "__main__":
    test_get_dst_service()
    test_get_dst_criticality()
    test_get_dst_role()
    test_build_triage_context()
    test_build_triage_context_enrichment_off()
    test_compute_metrics()
    test_evaluate_split()
    print("\nSemua test Fase 4 lolos!")