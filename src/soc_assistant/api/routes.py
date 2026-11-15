"""Endpoint REST FastAPI untuk SOC Assistant."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from soc_assistant.config import PROJECT_ROOT, settings
from soc_assistant.db import repo
from soc_assistant.db.schema import get_connection
from soc_assistant.grouping import persist_groups
from soc_assistant.ingest import ingest_file
from soc_assistant.llm.factory import create_client, provider_label
from soc_assistant.triage.service import as_enrichment, triage_batch, triage_group

router = APIRouter()


def get_db():
    conn = get_connection()
    try:
        yield conn
    finally:
        conn.close()


def _json_field(value: Any) -> Any:
    if value is None or isinstance(value, (list, dict)):
        return value
    try:
        return json.loads(value)
    except (json.JSONDecodeError, TypeError):
        return value


def _triage_payload(result: dict[str, Any]) -> dict[str, Any]:
    payload = dict(result)
    for key in ("indicators", "recommended_actions"):
        payload[key] = _json_field(payload.get(key))
    return payload


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------

class IngestRequest(BaseModel):
    path: str = Field(..., description="Path file EVE (relatif root repo atau absolut)")
    group: bool = Field(default=True, description="Langsung hitung grup setelah ingest")


class TriageRequest(BaseModel):
    model: Optional[str] = None
    prompt_version: Optional[str] = None
    enrichment: str = Field(default=settings.ENRICHMENT, pattern="^(on|off)$")
    force: bool = False


class BatchRequest(TriageRequest):
    split: Optional[str] = Field(default=None, pattern="^(dev|test)$")
    limit: Optional[int] = Field(default=None, ge=1)


class FeedbackRequest(BaseModel):
    triage_result_id: int
    is_correct: bool
    correct_severity: Optional[str] = Field(
        default=None, pattern="^(info|low|medium|high|critical)$"
    )
    comment: Optional[str] = None


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.post("/ingest")
def ingest(request: IngestRequest, conn: sqlite3.Connection = Depends(get_db)):
    path = Path(request.path)
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"File tidak ditemukan: {path}")
    try:
        stats = ingest_file(path, settings.resolved_db_path(), auto_init=False)
        groups = persist_groups(conn) if request.group else None
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ingested": stats, "groups": groups}


@router.get("/groups")
def list_groups(
    status: Optional[str] = Query(default=None, pattern="^(labeled|unlabeled|triaged|untriaged)$"),
    severity: Optional[str] = Query(default=None, pattern="^(info|low|medium|high|critical)$"),
    since: Optional[str] = None,
    until: Optional[str] = None,
    limit: int = Query(default=200, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    conn: sqlite3.Connection = Depends(get_db),
):
    rows = repo.list_groups(
        conn,
        status=status,
        severity=severity,
        since=since,
        until=until,
        limit=limit,
        offset=offset,
    )
    return {"count": len(rows), "items": rows}


@router.get("/groups/{group_id}")
def group_detail(group_id: int, conn: sqlite3.Connection = Depends(get_db)):
    group = repo.get_group(conn, group_id)
    if group is None:
        raise HTTPException(status_code=404, detail="Group tidak ditemukan")
    latest = repo.latest_triage(conn, group_id)
    return {
        "group": group,
        "alerts": repo.get_group_alerts(conn, group_id),
        "label": repo.get_label(conn, group_id),
        "triage": _triage_payload(latest) if latest else None,
        "feedback": repo.feedback_for_triage(conn, latest["id"]) if latest else [],
    }


@router.post("/groups/{group_id}/triage")
def run_triage(
    group_id: int,
    request: TriageRequest,
    conn: sqlite3.Connection = Depends(get_db),
):
    try:
        result = triage_group(
            conn,
            group_id,
            model=request.model,
            prompt_version=request.prompt_version,
            enrichment=request.enrichment,
            force=request.force,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Triase gagal: {exc}") from exc
    return _triage_payload(result)


@router.post("/triage/batch")
def run_batch(request: BatchRequest, conn: sqlite3.Connection = Depends(get_db)):
    result = triage_batch(
        conn,
        model=request.model,
        prompt_version=request.prompt_version,
        enrichment=request.enrichment,
        split=request.split,
        limit=request.limit,
        force=request.force,
    )
    return result


@router.post("/feedback")
def submit_feedback(
    request: FeedbackRequest, conn: sqlite3.Connection = Depends(get_db)
):
    triage = repo.get_triage_result(conn, request.triage_result_id)
    if triage is None:
        raise HTTPException(status_code=404, detail="triage_result tidak ditemukan")
    feedback_id = repo.insert_feedback(
        conn,
        triage_result_id=request.triage_result_id,
        is_correct=request.is_correct,
        correct_severity=request.correct_severity,
        comment=request.comment,
    )
    return {"id": feedback_id, "status": "saved"}


@router.get("/stats")
def get_stats(conn: sqlite3.Connection = Depends(get_db)):
    return repo.stats(conn)


@router.get("/eval/runs")
def eval_runs(
    limit: int = Query(default=100, ge=1, le=500),
    conn: sqlite3.Connection = Depends(get_db),
):
    rows = repo.list_eval_runs(conn, limit=limit)
    return {"count": len(rows), "items": rows}


@router.get("/eval/runs/{run_id}")
def eval_run_detail(run_id: int, conn: sqlite3.Connection = Depends(get_db)):
    run = repo.get_eval_run(conn, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Run tidak ditemukan")
    return {
        "run": run,
        "metrics": run.get("metrics", {}),
        "errors": repo.list_run_errors(conn, run_id, limit=100),
    }


@router.get("/health")
def health(conn: sqlite3.Connection = Depends(get_db)):
    try:
        conn.execute("SELECT 1").fetchone()
        database = {"ok": True}
    except Exception as exc:
        database = {"ok": False, "error": str(exc)}

    llm = create_client().check_health()
    healthy = bool(database.get("ok") and llm.get("ok"))
    return {
        "status": "ok" if healthy else "degraded",
        "database": database,
        "provider": provider_label(),
        "llm": llm,
        # Nama lama dipertahankan agar klien yang sudah ada tidak rusak.
        "ollama": llm,
        "enrichment": as_enrichment(settings.ENRICHMENT),
        "prompt_version": settings.PROMPT_VERSION,
    }
