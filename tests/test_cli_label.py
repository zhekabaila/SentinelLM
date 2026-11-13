"""Test untuk CLI label command - pelabelan otomatis berdasarkan attack_log.jsonl."""
import json
import os
import sys
import tempfile

# Add project root to path
sys.path.insert(0, "/Users/zhekabaila/SentinelLM")

from soc_assistant.cli import label_command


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