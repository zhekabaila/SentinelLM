"""Test CLI end-to-end pada database sementara."""

from __future__ import annotations

import json
from datetime import timedelta

from helpers import BASE_TS, iso, make_event
from soc_assistant import cli


def write_inputs(tmp_path, groups: int = 2):
    events = []
    runs = []
    for index in range(groups):
        signature_id = 1000 + index
        start = BASE_TS + timedelta(minutes=index * 5)
        for offset in (0, 2):
            event = make_event(
                ts=start + timedelta(seconds=offset),
                flow_id=index * 10 + offset + 1,
                signature_id=signature_id,
                signature=f"signature {index}",
            )
            events.append(event)
        runs.append(
            {
                "run_id": f"run-{index}",
                "attack_type": "web_sqli" if index == 0 else "benign",
                "expected_severity": "high" if index == 0 else "info",
                "src_ip": "172.28.0.10",
                "dst_ip": "172.28.0.20",
                "start_ts": iso(start - timedelta(seconds=1)),
                "end_ts": iso(start + timedelta(seconds=5)),
            }
        )
    eve_path = tmp_path / "eve.json"
    eve_path.write_text(json.dumps(events), encoding="utf-8")
    log_path = tmp_path / "attack_log.jsonl"
    log_path.write_text(
        "\n".join(json.dumps(run) for run in runs) + "\n", encoding="utf-8"
    )
    return eve_path, log_path


def test_pipeline_and_status(conn, tmp_path, capsys):
    eve_path, log_path = write_inputs(tmp_path)
    code = cli.main(
        [
            "pipeline",
            "--eve",
            str(eve_path),
            "--attack-log",
            str(log_path),
            "--seed",
            "1",
        ]
    )
    assert code == 0
    output = capsys.readouterr().out
    assert '"groups": 2' in output

    assert conn.execute("SELECT COUNT(*) FROM alert_groups").fetchone()[0] == 2
    assert conn.execute("SELECT COUNT(*) FROM labels").fetchone()[0] == 2

    assert cli.main(["status"]) == 0
    status = json.loads(capsys.readouterr().out)
    assert status["groups"] == 2
    assert status["labels"] == 2
    assert status["split_distribution"]


def test_group_and_split_commands(conn, tmp_path, capsys):
    eve_path, _ = write_inputs(tmp_path, groups=1)
    assert cli.main(["ingest", str(eve_path)]) == 0
    assert cli.main(["group", "--window", "60"]) == 0
    assert conn.execute("SELECT COUNT(*) FROM alert_groups").fetchone()[0] == 1


def test_label_command_without_split(conn, tmp_path, capsys):
    eve_path, log_path = write_inputs(tmp_path, groups=1)
    assert cli.main(["ingest", str(eve_path)]) == 0
    assert cli.main(["group"]) == 0
    assert cli.main(["label", "--attack-log", str(log_path), "--no-split"]) == 0
    label = conn.execute("SELECT * FROM labels").fetchone()
    assert label["gt_attack_type"] == "web_sqli"
    assert label["split"] == "dev"


def test_triage_command_uses_service(conn, tmp_path, monkeypatch, capsys):
    eve_path, _ = write_inputs(tmp_path, groups=1)
    assert cli.main(["ingest", str(eve_path)]) == 0
    assert cli.main(["group"]) == 0

    monkeypatch.setattr(
        cli,
        "triage_batch",
        lambda conn, **kwargs: {"processed": 1, "errors": [], "group_ids": [1]},
    )
    assert cli.main(["triage"]) == 0
    assert '"processed": 1' in capsys.readouterr().out
