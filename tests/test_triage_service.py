"""Test layanan triase: simpan hasil, cache, flag konsistensi."""

from __future__ import annotations

import json
from datetime import timedelta

from helpers import BASE_TS, FakeLLM, make_event
from soc_assistant.config import settings
from soc_assistant.grouping import persist_groups
from soc_assistant.ingest import ingest_events
from soc_assistant.triage.service import as_enrichment, triage_batch, triage_group


def seed_group(conn, count: int = 2) -> int:
    ingest_events(
        conn,
        [
            make_event(ts=BASE_TS + timedelta(seconds=index), flow_id=index + 1)
            for index in range(count)
        ],
    )
    persist_groups(conn)
    return int(conn.execute("SELECT id FROM alert_groups").fetchone()[0])


def test_as_enrichment():
    assert as_enrichment(True) == "on"
    assert as_enrichment(False) == "off"
    assert as_enrichment("OFF") == "off"
    assert as_enrichment(None) in {"on", "off"}


def test_triage_group_persists_result_and_raw(conn):
    group_id = seed_group(conn)
    client = FakeLLM()
    result = triage_group(conn, group_id, client=client, force=True)

    assert result["valid_json"] == 1
    assert result["triage_result_id"] > 0
    assert client.calls and "<alert_data>" in client.calls[0]["user_prompt"]

    row = conn.execute("SELECT * FROM triage_results").fetchone()
    assert row["group_id"] == group_id
    assert row["severity"] == "high"
    assert row["raw_response"]
    run = conn.execute("SELECT * FROM eval_runs WHERE id = ?", (row["run_id"],)).fetchone()
    assert run["kind"] == "live"


def test_live_run_config_has_provider_metadata_without_key(conn, monkeypatch):
    monkeypatch.setattr(settings, "LLM_API_KEY", "sk-secret-tidak-boleh-masuk-db")
    group_id = seed_group(conn)
    result = triage_group(conn, group_id, client=FakeLLM(), force=True)

    row = conn.execute(
        "SELECT config_json FROM eval_runs WHERE id = ?", (result["run_id"],)
    ).fetchone()
    config = json.loads(row["config_json"])
    assert config["provider"] == "ollama"
    assert config["base_url"] == settings.OLLAMA_URL
    assert config["model"] == settings.OLLAMA_MODEL
    assert config["prompt_version"] == settings.PROMPT_VERSION
    assert config["source"] == "api/dashboard"
    assert "sk-secret-tidak-boleh-masuk-db" not in row["config_json"]


def test_triage_group_cache(conn):
    group_id = seed_group(conn)
    client = FakeLLM()
    first = triage_group(conn, group_id, client=client, force=True)
    assert first.get("cached") is False

    second = triage_group(conn, group_id, client=client)
    assert second["cached"] is True
    assert len(client.calls) == 1
    assert conn.execute("SELECT COUNT(*) FROM triage_results").fetchone()[0] == 1


def test_triage_group_force_bypasses_cache(conn):
    group_id = seed_group(conn)
    client = FakeLLM()
    triage_group(conn, group_id, client=client, force=True)
    triage_group(conn, group_id, client=client, force=True)
    assert conn.execute("SELECT COUNT(*) FROM triage_results").fetchone()[0] == 2


def test_inconsistent_false_positive_flagged(conn):
    group_id = seed_group(conn)
    client = FakeLLM(
        [
            {
                "verdict": "false_positive",
                "severity": "high",
                "attack_category": "web_sqli",
                "confidence": 0.5,
                "summary": "x",
                "reasoning": "y",
                "indicators": [],
                "recommended_actions": [],
                "valid_json": 1,
            }
        ]
    )
    result = triage_group(conn, group_id, client=client, force=True)
    assert result["inconsistent"] == 1


def test_triage_batch_processes_groups(conn):
    # Dua grup: signature berbeda agar tidak digabung.
    ingest_events(
        conn,
        [
            make_event(flow_id=1, signature_id=111, signature="sig A"),
            make_event(flow_id=2, signature_id=222, signature="sig B"),
        ],
    )
    persist_groups(conn)
    client = FakeLLM()
    result = triage_batch(conn, client=client)
    assert result["processed"] == 2
    assert result["errors"] == []
    assert conn.execute("SELECT COUNT(*) FROM triage_results").fetchone()[0] == 2


def test_triage_batch_records_errors(conn):
    ingest_events(conn, [make_event(flow_id=1)])
    persist_groups(conn)

    class BrokenClient(FakeLLM):
        def triage(self, *args, **kwargs):
            raise RuntimeError("ollama down")

    result = triage_batch(conn, client=BrokenClient())
    assert result["processed"] == 0
    assert result["errors"][0]["error"] == "ollama down"
