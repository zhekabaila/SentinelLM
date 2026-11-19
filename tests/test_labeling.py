"""Test pelabelan otomatis dan pembagian split."""

from __future__ import annotations

import json
from datetime import timedelta

from helpers import BASE_TS, add_group, add_label, iso
from soc_assistant.db.schema import get_meta
from soc_assistant.labeling import assign_splits, label_groups, load_attack_log


def write_attack_log(tmp_path, runs):
    path = tmp_path / "attack_log.jsonl"
    path.write_text("\n".join(json.dumps(run) for run in runs) + "\n", encoding="utf-8")
    return path


def test_load_attack_log(tmp_path):
    path = write_attack_log(tmp_path, [{"run_id": "x"}])
    assert load_attack_log(path) == [{"run_id": "x"}]


def test_label_matching_and_benign(conn, tmp_path):
    attack_group = add_group(conn, group_key="a")
    benign_group = add_group(
        conn, group_key="b", src_ip="172.28.0.11", signature_id=2000008
    )
    runs = [
        {
            "run_id": "sqli-1",
            "attack_type": "web_sqli",
            "expected_severity": "high",
            "src_ip": "172.28.0.10",
            "dst_ip": "172.28.0.20",
            "start_ts": iso(BASE_TS - timedelta(seconds=1)),
            "end_ts": iso(BASE_TS + timedelta(seconds=30)),
        },
        {
            "run_id": "benign-1",
            "attack_type": "benign",
            "expected_severity": "info",
            "src_ip": "172.28.0.11",
            "dst_ip": "172.28.0.20",
            "start_ts": iso(BASE_TS - timedelta(seconds=1)),
            "end_ts": iso(BASE_TS + timedelta(seconds=30)),
        },
    ]
    stats = label_groups(conn, write_attack_log(tmp_path, runs))
    assert stats["labeled"] == 2

    attack_label = conn.execute(
        "SELECT * FROM labels WHERE group_id = ?", (attack_group,)
    ).fetchone()
    assert attack_label["gt_attack_type"] == "web_sqli"
    assert attack_label["gt_severity"] == "high"
    assert attack_label["gt_is_attack"] == 1

    benign_label = conn.execute(
        "SELECT * FROM labels WHERE group_id = ?", (benign_group,)
    ).fetchone()
    assert benign_label["gt_attack_type"] == "benign"
    assert benign_label["gt_severity"] == "info"
    assert benign_label["gt_is_attack"] == 0


def test_label_prefers_nearest_run_when_windows_overlap(conn, tmp_path):
    """Regresi: login XSS tidak boleh dilabeli SQLi yang baru saja selesai."""
    group_id = add_group(
        conn,
        group_key="xss-login",
        first_ts=iso(BASE_TS + timedelta(seconds=3, milliseconds=335)),
        signature="ET WEB DVWA Login Brute Force Attempt",
        signature_id=2000009,
    )
    runs = [
        {
            "run_id": "sqli-1",
            "attack_type": "web_sqli",
            "expected_severity": "high",
            "src_ip": "172.28.0.10",
            "dst_ip": "172.28.0.20",
            "start_ts": iso(BASE_TS),
            "end_ts": iso(BASE_TS + timedelta(seconds=2)),
        },
        {
            "run_id": "xss-1",
            "attack_type": "web_xss",
            "expected_severity": "medium",
            "src_ip": "172.28.0.10",
            "dst_ip": "172.28.0.20",
            "start_ts": iso(BASE_TS + timedelta(seconds=3)),
            "end_ts": iso(BASE_TS + timedelta(seconds=3)),
        },
    ]
    label_groups(conn, write_attack_log(tmp_path, runs))
    label = conn.execute("SELECT * FROM labels WHERE group_id = ?", (group_id,)).fetchone()
    assert label["gt_attack_type"] == "web_xss"
    assert label["gt_severity"] == "medium"
    assert label["attack_run_id"] == "xss-1"


def test_label_directory_enum_not_reconnaissance(conn, tmp_path):
    """Regresi: directory enumeration tidak boleh memakai run port scan lama."""
    group_id = add_group(
        conn,
        group_key="direnum",
        first_ts=iso(BASE_TS + timedelta(seconds=3, milliseconds=569)),
        signature="ET WEB Directory Enumeration Attempt",
        signature_id=2000010,
    )
    runs = [
        {
            "run_id": "recon-1",
            "attack_type": "reconnaissance",
            "expected_severity": "low",
            "src_ip": "172.28.0.10",
            "dst_ip": "172.28.0.20",
            "start_ts": iso(BASE_TS),
            "end_ts": iso(BASE_TS),
        },
        {
            "run_id": "direnum-1",
            "attack_type": "web_dir_enum",
            "expected_severity": "low",
            "src_ip": "172.28.0.10",
            "dst_ip": "172.28.0.20",
            "start_ts": iso(BASE_TS + timedelta(seconds=3)),
            "end_ts": iso(BASE_TS + timedelta(seconds=3)),
        },
    ]
    label_groups(conn, write_attack_log(tmp_path, runs))
    label = conn.execute("SELECT * FROM labels WHERE group_id = ?", (group_id,)).fetchone()
    assert label["gt_attack_type"] == "web_dir_enum"
    assert label["attack_run_id"] == "direnum-1"


def test_label_unmatched_marked_for_review(conn, tmp_path):
    add_group(conn)
    stats = label_groups(conn, write_attack_log(tmp_path, []))
    assert stats["unmatched"] == 1
    assert stats["needs_review"] == 1
    label = conn.execute("SELECT * FROM labels").fetchone()
    assert label["gt_attack_type"] == "benign"
    assert "needs_review" in label["notes"]


def test_label_preserves_manual(conn, tmp_path):
    group_id = add_group(conn)
    add_label(
        conn,
        group_id,
        gt_severity="critical",
        gt_attack_type="web_sqli",
        label_source="manual",
        notes="diputuskan analis",
    )
    stats = label_groups(conn, write_attack_log(tmp_path, []))
    assert stats["skipped_existing"] == 1
    label = conn.execute("SELECT * FROM labels WHERE group_id = ?", (group_id,)).fetchone()
    assert label["gt_severity"] == "critical"
    assert label["label_source"] == "manual"


def test_label_multiple_runs_flagged_needs_review(conn, tmp_path):
    add_group(conn)
    runs = [
        {
            "run_id": f"run-{index}",
            "attack_type": "web_xss",
            "expected_severity": "medium",
            "src_ip": "172.28.0.10",
            "dst_ip": "172.28.0.20",
            "start_ts": iso(BASE_TS),
            "end_ts": iso(BASE_TS + timedelta(seconds=5)),
        }
        for index in range(2)
    ]
    stats = label_groups(conn, write_attack_log(tmp_path, runs))
    assert stats["needs_review"] == 1


def test_assign_splits_stratified_and_frozen(conn):
    for index in range(10):
        group_id = add_group(
            conn,
            group_key=f"g{index}",
            first_ts=iso(BASE_TS + timedelta(minutes=index)),
        )
        add_label(
            conn,
            group_id,
            gt_attack_type="web_sqli" if index % 2 else "benign",
            gt_severity="high" if index % 2 else "info",
        )

    result = assign_splits(conn, dev_ratio=0.4, seed=7)
    assert result["skipped"] is False
    assert result["dev"] + result["test"] == 10
    assert result["dev"] > 0 and result["test"] > 0
    assert get_meta(conn, "split_frozen") == "1"

    second = assign_splits(conn, dev_ratio=0.4, seed=7)
    assert second["skipped"] is True

    forced = assign_splits(conn, dev_ratio=0.5, seed=99, force=True)
    assert forced["skipped"] is False
