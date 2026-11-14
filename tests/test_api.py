"""Test endpoint FastAPI memakai database sementara."""

from __future__ import annotations

import json
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from helpers import BASE_TS, add_group, add_label, add_run, add_triage, iso, make_event
from soc_assistant.api import routes
from soc_assistant.api.main import app
from soc_assistant.db import repo


@pytest.fixture
def client(db_path, conn, monkeypatch):
    # Hindari panggilan jaringan ke Ollama.
    monkeypatch.setattr(
        "soc_assistant.llm.ollama_client.OllamaClient.check_health",
        lambda self: {"ok": True, "model_available": True, "models": ["test"]},
    )
    with TestClient(app) as test_client:
        yield test_client


def test_root_and_health(client):
    root = client.get("/")
    assert root.status_code == 200
    assert root.json()["model"]

    health = client.get("/health")
    assert health.status_code == 200
    body = health.json()
    assert body["status"] == "ok"
    assert body["ollama"]["ok"] is True


def test_groups_and_detail(client, conn):
    group_id = add_group(conn)
    add_label(conn, group_id, gt_severity="high", split="test")
    run_id = add_run(conn)
    add_triage(conn, group_id, run_id)

    response = client.get("/groups")
    assert response.status_code == 200
    payload = response.json()
    assert payload["count"] == 1
    assert payload["items"][0]["id"] == group_id

    detail = client.get(f"/groups/{group_id}")
    assert detail.status_code == 200
    body = detail.json()
    assert body["group"]["id"] == group_id
    assert body["label"]["gt_severity"] == "high"
    assert body["triage"]["severity"] == "high"
    assert body["triage"]["recommended_actions"] == ["periksa log"]

    assert client.get("/groups/99999").status_code == 404


def test_groups_filter(client, conn):
    attack = add_group(conn, group_key="a")
    add_label(conn, attack, gt_severity="high", split="test")
    add_group(conn, group_key="b", src_ip="172.28.0.11")
    assert client.get("/groups?status=labeled").json()["count"] == 1
    assert client.get("/groups?status=unlabeled").json()["count"] == 1


def test_triage_endpoint(client, conn, monkeypatch):
    group_id = add_group(conn)

    def fake_triage_group(conn, group_id, **kwargs):
        return {
            "group_id": group_id,
            "severity": "high",
            "verdict": "true_positive",
            "attack_category": "web_sqli",
            "confidence": 0.9,
            "indicators": ["UNION"],
            "recommended_actions": ["blokir"],
            "valid_json": 1,
            "cached": False,
        }

    monkeypatch.setattr(routes, "triage_group", fake_triage_group)
    response = client.post(f"/groups/{group_id}/triage", json={"enrichment": "on"})
    assert response.status_code == 200
    assert response.json()["indicators"] == ["UNION"]


def test_batch_endpoint(client, conn, monkeypatch):
    monkeypatch.setattr(
        routes,
        "triage_batch",
        lambda conn, **kwargs: {"processed": 3, "errors": []},
    )
    response = client.post("/triage/batch", json={"limit": 3})
    assert response.status_code == 200
    assert response.json()["processed"] == 3


def test_feedback_endpoint(client, conn):
    group_id = add_group(conn)
    run_id = add_run(conn)
    triage_id = add_triage(conn, group_id, run_id)

    response = client.post(
        "/feedback",
        json={
            "triage_result_id": triage_id,
            "is_correct": False,
            "correct_severity": "critical",
            "comment": "bukti eksploitasi berhasil",
        },
    )
    assert response.status_code == 200
    feedback = repo.feedback_for_triage(conn, triage_id)
    assert len(feedback) == 1
    assert feedback[0]["correct_severity"] == "critical"

    missing = client.post(
        "/feedback", json={"triage_result_id": 9999, "is_correct": True}
    )
    assert missing.status_code == 404


def test_eval_runs_endpoint(client, conn):
    run_id = add_run(conn, name="api-run")
    repo.finish_eval_run(conn, run_id, {"n": 1})

    listing = client.get("/eval/runs")
    assert listing.status_code == 200
    assert listing.json()["items"][0]["name"] == "api-run"

    detail = client.get(f"/eval/runs/{run_id}")
    assert detail.status_code == 200
    assert detail.json()["metrics"]["n"] == 1
    assert client.get("/eval/runs/9999").status_code == 404


def test_ingest_endpoint(client, conn, tmp_path):
    eve_file = tmp_path / "eve.json"
    eve_file.write_text(
        json.dumps(
            [
                make_event(flow_id=1),
                make_event(ts=BASE_TS + timedelta(seconds=10), flow_id=2),
            ]
        ),
        encoding="utf-8",
    )
    response = client.post("/ingest", json={"path": str(eve_file), "group": True})
    assert response.status_code == 200
    body = response.json()
    assert body["ingested"]["ingested"] == 2
    assert body["groups"] == 1

    missing = client.post("/ingest", json={"path": "/no/such/file.json"})
    assert missing.status_code == 404


def test_stats_endpoint(client, conn):
    add_group(conn)
    response = client.get("/stats")
    assert response.status_code == 200
    assert response.json()["groups"] == 1
