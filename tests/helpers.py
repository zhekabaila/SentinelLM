"""Helper pembuat data untuk test (bukan fixture)."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any

BASE_TS = datetime(2026, 11, 20, 8, 0, 0, tzinfo=timezone.utc)


def iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond // 1000:03d}Z"


def make_event(
    *,
    ts: datetime | None = None,
    src_ip: str = "172.28.0.10",
    dst_ip: str = "172.28.0.20",
    signature_id: int = 2024311,
    signature: str = "ET INFO Potential SQL Injection Attack size (UNION SELECT)",
    category: str = "attempted-recon",
    severity: int = 2,
    dst_port: int = 80,
    payload: str = "id=1' UNION SELECT NULL--",
    flow_id: int | None = None,
    http: bool = True,
) -> dict[str, Any]:
    ts = ts or BASE_TS
    event: dict[str, Any] = {
        "timestamp": iso(ts),
        "flow_id": flow_id or int(ts.timestamp() * 1000) % 10**15,
        "event_type": "alert",
        "src_ip": src_ip,
        "src_port": 40000,
        "dest_ip": dst_ip,
        "dest_port": dst_port,
        "proto": "TCP",
        "alert": {
            "signature_id": signature_id,
            "signature": signature,
            "category": category,
            "severity": severity,
        },
        "payload_printable": payload,
    }
    if http:
        event["http"] = {
            "http_method": "GET",
            "url": "/dvwa/",
            "status": 200,
            "http_user_agent": "curl/8.5.0",
        }
    return event


def add_group(
    conn,
    *,
    group_key: str = "2024311|172.28.0.10|172.28.0.20",
    first_ts: str | None = None,
    src_ip: str = "172.28.0.10",
    dst_ip: str = "172.28.0.20",
    signature_id: int = 2024311,
    signature: str = "ET INFO Potential SQL Injection Attack size (UNION SELECT)",
    category: str = "attempted-recon",
    source_severity: int = 2,
    alert_count: int = 3,
) -> int:
    first_ts = first_ts or iso(BASE_TS)
    last_ts = iso(
        datetime.fromisoformat(first_ts.replace("Z", "+00:00"))
        + timedelta(seconds=alert_count)
    )
    cursor = conn.execute(
        """INSERT INTO alert_groups
           (group_key, signature_id, signature, category, source_severity,
            src_ip, dst_ip, dst_ports, first_ts, last_ts, alert_count)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            group_key,
            signature_id,
            signature,
            category,
            source_severity,
            src_ip,
            dst_ip,
            json.dumps([80]),
            first_ts,
            last_ts,
            alert_count,
        ),
    )
    conn.commit()
    return int(cursor.lastrowid)


def add_label(
    conn,
    group_id: int,
    *,
    gt_severity: str = "high",
    gt_attack_type: str = "web_sqli",
    gt_is_attack: int | None = None,
    split: str = "test",
    label_source: str = "manual",
    notes: str | None = None,
) -> None:
    if gt_is_attack is None:
        gt_is_attack = 0 if gt_attack_type == "benign" else 1
    conn.execute(
        """INSERT INTO labels
           (group_id, gt_is_attack, gt_attack_type, gt_severity,
            label_source, split, notes)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (
            group_id,
            gt_is_attack,
            gt_attack_type,
            gt_severity,
            label_source,
            split,
            notes,
        ),
    )
    conn.commit()


def add_run(
    conn, *, name: str = "test-run", kind: str = "eval", split: str | None = "test"
) -> int:
    cursor = conn.execute(
        """INSERT INTO eval_runs
           (name, kind, model, prompt_version, enrichment, split, config_json)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (name, kind, "test-model", "v1", 1, split, "{}"),
    )
    conn.commit()
    return int(cursor.lastrowid)


def add_triage(
    conn,
    group_id: int,
    run_id: int,
    *,
    severity: str | None = "high",
    verdict: str | None = "true_positive",
    attack_category: str | None = "web_sqli",
    valid_json: int = 1,
    inconsistent: int = 0,
    confidence: float = 0.9,
    latency_ms: int = 1200,
    attempts: int = 1,
) -> int:
    cursor = conn.execute(
        """INSERT INTO triage_results
           (group_id, run_id, verdict, severity, attack_category, confidence,
            summary, reasoning, recommended_actions, indicators, valid_json,
            attempts, inconsistent, raw_response, latency_ms)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            group_id,
            run_id,
            verdict,
            severity,
            attack_category,
            confidence,
            "ringkasan",
            "alasan",
            json.dumps(["periksa log"]),
            json.dumps(["indikator"]),
            valid_json,
            attempts,
            inconsistent,
            json.dumps({"severity": severity}),
            latency_ms,
        ),
    )
    conn.commit()
    return int(cursor.lastrowid)


class FakeLLM:
    """Klien Ollama palsu untuk test tanpa jaringan."""

    def __init__(self, results: list[dict[str, Any]] | None = None) -> None:
        self.results = list(results or [])
        self.calls: list[dict[str, Any]] = []

    def triage(self, system_prompt: str, user_prompt: str, *, model: str | None = None):
        self.calls.append(
            {"system_prompt": system_prompt, "user_prompt": user_prompt, "model": model}
        )
        if self.results:
            result = dict(self.results.pop(0))
        else:
            result = {
                "verdict": "true_positive",
                "severity": "high",
                "attack_category": "web_sqli",
                "confidence": 0.9,
                "summary": "serangan terdeteksi",
                "reasoning": "payload UNION SELECT",
                "indicators": ["UNION SELECT"],
                "recommended_actions": ["periksa log"],
                "valid_json": 1,
                "attempts": 1,
                "latency_ms": 100,
                "raw_response": "{}",
            }
        result.setdefault("valid_json", 1)
        result.setdefault("attempts", 1)
        result.setdefault("latency_ms", 100)
        result.setdefault("raw_response", "{}")
        return result

    def check_health(self):
        return {"ok": True, "model_available": True, "models": ["test-model"]}
