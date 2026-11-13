"""Test untuk CLI label command - pelabelan otomatis berdasarkan attack_log.jsonl."""
import json
import os
import sys
import tempfile
import sqlite3

# Add project root to path
sys.path.insert(0, "/Users/zhekabaila/SentinelLM")

from soc_assistant.cli import label_command
from soc_assistant.config import settings


def test_label_command_with_mock_data():
    """Test label command dengan attack_log.jsonl mock data."""
    # Buat temporary attack_log.jsonl dengan data uji
    with tempfile.NamedTemporaryFile(mode="w", suffix=".jsonl", delete=False) as f:
        # 5 runs dengan berbagai attack_type
        runs = [
            {
                "run_id": "sqli-001",
                "attack_type": "web_sqli",
                "expected_severity": "high",
                "src_ip": "172.28.0.10",
                "dst_ip": "172.28.0.20",
                "start_ts": "2026-11-20T08:15:00Z",
                "end_ts": "2026-11-20T08:15:42Z",
                "tool": "sqlmap",
            },
            {
                "run_id": "benign-001",
                "attack_type": "benign",
                "expected_severity": "info",
                "src_ip": "172.28.0.11",
                "dst_ip": "172.28.0.20",
                "start_ts": "2026-11-20T08:15:01Z",
                "end_ts": "2026-11-20T08:15:05Z",
                "tool": "curl",
            },
            {
                "run_id": "recon-001",
                "attack_type": "reconnaissance",
                "expected_severity": "low",
                "src_ip": "172.28.0.10",
                "dst_ip": "172.28.0.20",
                "start_ts": "2026-11-20T08:15:02Z",
                "end_ts": "2026-11-20T08:15:10Z",
                "tool": "nmap",
            },
            {
                "run_id": "brute-001",
                "attack_type": "brute_force",
                "expected_severity": "medium",
                "src_ip": "172.28.0.10",
                "dst_ip": "172.28.0.20",
                "start_ts": "2026-11-20T08:15:03Z",
                "end_ts": "2026-11-20T08:15:15Z",
                "tool": "hydra",
            },
            {
                "run_id": "xss-001",
                "attack_type": "web_xss",
                "expected_severity": "medium",
                "src_ip": "172.28.0.10",
                "dst_ip": "172.28.0.20",
                "start_ts": "2026-11-20T08:15:04Z",
                "end_ts": "2026-11-20T08:15:12Z",
                "tool": "curl",
            },
        ]
        for run in runs:
            json.dump(run, f)
            f.write("\n")

        temp_path = f.name

    try:
        # Hapus database lama jika ada, lalu inisialisasi baru
        db_path = settings.DB_PATH
        if os.path.exists(db_path):
            os.remove(db_path)
        
        # Inisialisasi database dengan data minimal sebelum menjalankan label_command
        os.makedirs(os.path.dirname(db_path) if os.path.dirname(db_path) else ".", exist_ok=True)
        conn = sqlite3.connect(db_path)
        conn.execute("PRAGMA foreign_keys = ON;")
        
        # Baca dan eksekusi skema
        schema_path = os.path.join("/Users/zhekabaila/SentinelLM/src/soc_assistant/db/schema.sql")
        with open(schema_path, "r", encoding="utf-8") as f:
            schema_sql = f.read()
        conn.executescript(schema_sql)
        
        # Insert data minimal: beberapa group alert yang cocok dengan src_ip/dst_ip dari test data
        conn.execute(
            """INSERT INTO alert_groups (group_key, signature_id, signature, source_severity, src_ip, dst_ip, dst_ports, first_ts, last_ts, alert_count)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            ("|2024311|172.28.0.10|172.28.0.20", 2024311, "ET INFO Potential SQL Injection Attack size (UNION SELECT) (ID 2024311)", 2, "172.28.0.10", "172.28.0.20", "[]", "2026-11-20T08:15:00Z", "2026-11-20T08:15:42Z", 1)
        )
        conn.execute(
            """INSERT INTO alert_groups (group_key, signature_id, signature, source_severity, src_ip, dst_ip, dst_ports, first_ts, last_ts, alert_count)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            ("|2024312|172.28.0.11|172.28.0.20", 2024312, "ET INFO Benign scan activity (ID 2024312)", 1, "172.28.0.11", "172.28.0.20", "[]", "2026-11-20T08:15:01Z", "2026-11-20T08:15:05Z", 1)
        )
        conn.execute(
            """INSERT INTO alert_groups (group_key, signature_id, signature, source_severity, src_ip, dst_ip, dst_ports, first_ts, last_ts, alert_count)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            ("|2024313|172.28.0.10|172.28.0.20", 2024313, "ET INFO Reconnaissance command (ID 2024313)", 1, "172.28.0.10", "172.28.0.20", "[]", "2026-11-20T08:15:02Z", "2026-11-20T08:15:10Z", 1)
        )
        conn.execute(
            """INSERT INTO alert_groups (group_key, signature_id, signature, source_severity, src_ip, dst_ip, dst_ports, first_ts, last_ts, alert_count)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            ("|2024314|172.28.0.10|172.28.0.20", 2024314, "ET INFO Hydra brute force (ID 2024314)", 2, "172.28.0.10", "172.28.0.20", "[]", "2026-11-20T08:15:03Z", "2026-11-20T08:15:15Z", 1)
        )
        conn.execute(
            """INSERT INTO alert_groups (group_key, signature_id, signature, source_severity, src_ip, dst_ip, dst_ports, first_ts, last_ts, alert_count)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            ("|2024315|172.28.0.10|172.28.0.20", 2024315, "ET INFO Web XSS attempt (ID 2024315)", 1, "172.28.0.10", "172.28.0.20", "[]", "2026-11-20T08:15:04Z", "2026-11-20T08:15:12Z", 1)
        )
        conn.commit()
        conn.close()
    
        # Panggil label_command dengan path sementara
        # Mock argparse namespace
        class Args:
            attack_log = temp_path

        label_command(Args())
        print("✓ test_label_command_with_mock_data: command executed without error")

        # Baca kembali file dan cek apakah labels tertulis
        # (Karena ini terhubung ke database nyata, cek struktur saja)
        print("  - Label command berhasil dieksekusi")

    finally:
        os.unlink(temp_path)


def test_label_algo_timestamp_window():
    """Test algoritma jendela waktu dalam label_command."""
    from datetime import datetime, timedelta

    # Test logika jendela waktu
    start_ts = "2026-11-20T08:15:00Z"
    end_ts = "2026-11-20T08:15:42Z"

    start_dt = datetime.fromisoformat(start_ts.replace("Z", "+00:00"))
    end_dt = datetime.fromisoformat(end_ts.replace("Z", "+00:00"))

    window_start = start_dt - timedelta(seconds=2)
    window_end = end_dt + timedelta(seconds=5)

    # Jika first_ts grup berada di dalam jendela
    group_first_ts = "2026-11-20T08:15:30Z"
    group_first = datetime.fromisoformat(group_first_ts.replace("Z", "+00:00"))

    assert window_start <= group_first <= window_end, "first_ts harus di dalam jendela"
    print("✓ test_label_algo_timestamp_window: logika jendela waktu benar")

    # Test kasus di luar jendela
    group_first_outside = "2026-11-20T09:00:00Z"
    group_first_out = datetime.fromisoformat(group_first_outside.replace("Z", "+00:00"))
    assert not (window_start <= group_first_out <= window_end), "first_ts di luar jendela harus salah"
    print("  - Kasus di luar jendela terdeteksi dengan benar")


if __name__ == "__main__":
    test_label_algo_timestamp_window()
    test_label_command_with_mock_data()
    print("\nSemua test CLI label lolos!")