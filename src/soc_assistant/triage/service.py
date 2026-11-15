"""Layanan triase: orkestrasi DB -> enrichment -> LLM -> triage_results."""

from __future__ import annotations

from typing import Any, Optional

from soc_assistant.config import settings
from soc_assistant.db import repo
from soc_assistant.enrich import build_context_from_group
from soc_assistant.llm.factory import LLMClient, llm_metadata
from soc_assistant.triage.engine import TriageEngine


def as_enrichment(value: Any) -> str:
    """Normalisasi flag enrichment ke ``on``/``off``."""
    if isinstance(value, bool):
        return "on" if value else "off"
    text = str(value or settings.ENRICHMENT).strip().lower()
    return "on" if text in {"on", "1", "true", "yes"} else "off"


def triage_group(
    conn,
    group_id: int,
    *,
    model: Optional[str] = None,
    prompt_version: Optional[str] = None,
    enrichment: Any = None,
    force: bool = False,
    client: Optional[LLMClient] = None,
    provider: Optional[str] = None,
) -> dict[str, Any]:
    """Triase satu grup, memakai cache live bila konfigurasi sama."""
    model = model or settings.default_model(provider)
    prompt_version = prompt_version or settings.PROMPT_VERSION
    enrichment_flag = as_enrichment(enrichment)

    if not force:
        cached = repo.find_cached_triage(
            conn,
            group_id=group_id,
            model=model,
            prompt_version=prompt_version,
            enrichment=enrichment_flag == "on",
        )
        if cached:
            cached["cached"] = True
            return cached

    group = repo.get_group(conn, group_id)
    if group is None:
        raise ValueError(f"Group {group_id} tidak ditemukan")

    context = build_context_from_group(
        conn, group_id, enrichment=enrichment_flag
    )
    engine = TriageEngine(
        client=client,
        provider=provider,
        prompt_version=prompt_version,
        output_language=settings.OUTPUT_LANGUAGE,
    )
    result = engine.execute(context, model=model)

    run_id = repo.create_eval_run(
        conn,
        name=f"live-{model}-{prompt_version}-{enrichment_flag}",
        kind="live",
        model=model,
        prompt_version=prompt_version,
        enrichment=enrichment_flag == "on",
        split=None,
        config={
            "source": "api/dashboard",
            **llm_metadata(provider),
            "model": model,
            "prompt_version": prompt_version,
        },
    )
    result_id = repo.insert_triage_result(
        conn, group_id=group_id, run_id=run_id, result=result
    )
    repo.finish_eval_run(conn, run_id, {"group_id": group_id})
    result.update(
        {
            "group_id": group_id,
            "triage_result_id": result_id,
            "run_id": run_id,
            "cached": False,
            "enrichment": enrichment_flag,
        }
    )
    return result


def triage_batch(
    conn,
    *,
    model: Optional[str] = None,
    prompt_version: Optional[str] = None,
    enrichment: Any = None,
    split: Optional[str] = None,
    limit: Optional[int] = None,
    force: bool = False,
    client: Optional[LLMClient] = None,
    provider: Optional[str] = None,
) -> dict[str, Any]:
    """Triase grup yang belum punya hasil live untuk konfigurasi ini."""
    model = model or settings.default_model(provider)
    prompt_version = prompt_version or settings.PROMPT_VERSION
    enrichment_flag = as_enrichment(enrichment)

    if split:
        rows = repo.groups_for_split(conn, split)
    else:
        rows = conn.execute(
            "SELECT id FROM alert_groups ORDER BY id"
        ).fetchall()
        rows = [dict(row) for row in rows]

    if limit:
        rows = rows[:limit]

    processed: list[int] = []
    errors: list[dict[str, Any]] = []
    for row in rows:
        group_id = int(row["id"])
        if not force:
            cached = repo.find_cached_triage(
                conn,
                group_id=group_id,
                model=model,
                prompt_version=prompt_version,
                enrichment=enrichment_flag == "on",
            )
            if cached:
                continue
        try:
            triage_group(
                conn,
                group_id,
                model=model,
                prompt_version=prompt_version,
                enrichment=enrichment_flag,
                force=True,
                client=client,
                provider=provider,
            )
            processed.append(group_id)
        except Exception as exc:  # lanjutkan batch, catat kegagalan
            errors.append({"group_id": group_id, "error": str(exc)})

    return {
        "model": model,
        "prompt_version": prompt_version,
        "enrichment": enrichment_flag,
        "split": split,
        "processed": len(processed),
        "group_ids": processed,
        "errors": errors,
    }
