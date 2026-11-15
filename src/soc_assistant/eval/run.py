"""CLI evaluasi berbasis database (tanpa data dummy)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Optional

from soc_assistant.config import PROJECT_ROOT, settings
from soc_assistant.db import repo
from soc_assistant.db.schema import get_connection, init_db
from soc_assistant.enrich import build_context_from_group
from soc_assistant.eval import evaluate_run
from soc_assistant.eval.report import write_run_artifacts
from soc_assistant.llm.factory import LLMClient, llm_metadata
from soc_assistant.triage.engine import TriageEngine
from soc_assistant.triage.service import as_enrichment


def _config(
    *,
    split: str,
    model: str,
    prompt_version: str,
    enrichment: str,
    name: str,
    provider: Optional[str] = None,
) -> dict[str, Any]:
    return {
        # Metadata provider tanpa API key.
        **llm_metadata(provider),
        "name": name,
        "split": split,
        "model": model,
        "prompt_version": prompt_version,
        "enrichment": enrichment,
        "temperature": settings.LLM_TEMPERATURE,
        "seed": settings.LLM_SEED,
        "num_ctx": settings.LLM_NUM_CTX,
        "num_predict": settings.LLM_NUM_PREDICT,
        "group_window_seconds": settings.GROUP_WINDOW_SECONDS,
        "payload_max_chars": settings.PAYLOAD_MAX_CHARS,
    }


def _stratified_limit(groups: list[dict[str, Any]], limit: int) -> list[dict[str, Any]]:
    """Ambil ``limit`` grup secara merata per ``gt_attack_type`` (deterministik)."""
    if limit <= 0 or limit >= len(groups):
        return groups[:limit] if limit > 0 else groups
    buckets: dict[str, list[dict[str, Any]]] = {}
    for group in groups:
        buckets.setdefault(str(group.get("gt_attack_type") or "other"), []).append(group)
    selected: list[dict[str, Any]] = []
    keys = sorted(buckets)
    while len(selected) < limit and any(buckets.values()):
        for key in keys:
            if buckets[key] and len(selected) < limit:
                selected.append(buckets[key].pop(0))
    return selected


def run_evaluation(
    *,
    split: str,
    model: Optional[str] = None,
    prompt_version: Optional[str] = None,
    enrichment: Any = None,
    name: Optional[str] = None,
    db_path: Optional[str | Path] = None,
    limit: Optional[int] = None,
    client: Optional[LLMClient] = None,
    provider: Optional[str] = None,
    out_dir: Optional[Path] = None,
) -> dict[str, Any]:
    """Triase semua grup berlabel pada split, lalu hitung dan simpan metrik."""
    model = model or settings.default_model(provider)
    prompt_version = prompt_version or settings.PROMPT_VERSION
    enrichment_flag = as_enrichment(enrichment)
    name = name or f"eval-{split}-{model}-{prompt_version}-{enrichment_flag}"

    init_db(db_path)
    conn = get_connection(db_path)
    try:
        groups = repo.groups_for_split(conn, split)
        if not groups:
            raise ValueError(
                f"Tidak ada grup berlabel pada split '{split}'. Jalankan ingest, "
                "group, label, dan split terlebih dahulu."
            )
        if limit:
            groups = _stratified_limit(groups, limit)

        config = _config(
            split=split,
            model=model,
            prompt_version=prompt_version,
            enrichment=enrichment_flag,
            name=name,
            provider=provider,
        )
        run_id = repo.create_eval_run(
            conn,
            name=name,
            kind="eval",
            model=model,
            prompt_version=prompt_version,
            enrichment=enrichment_flag == "on",
            split=split,
            config=config,
        )

        engine = TriageEngine(
            client=client,
            provider=provider,
            prompt_version=prompt_version,
            output_language=settings.OUTPUT_LANGUAGE,
        )
        failures = 0
        for group in groups:
            try:
                context = build_context_from_group(
                    conn, int(group["id"]), enrichment=enrichment_flag
                )
                result = engine.execute(context, model=model)
                repo.insert_triage_result(
                    conn, group_id=int(group["id"]), run_id=run_id, result=result
                )
            except Exception as exc:  # catat lalu lanjut; hasil kosong = salah
                failures += 1
                repo.insert_triage_result(
                    conn,
                    group_id=int(group["id"]),
                    run_id=run_id,
                    result={
                        "valid_json": 0,
                        "attempts": 1,
                        "latency_ms": 0,
                        "raw_response": f"pipeline error: {exc}",
                        "indicators": [],
                        "recommended_actions": [],
                    },
                )

        metrics = evaluate_run(conn, run_id)
        metrics["pipeline_failures"] = failures
        repo.finish_eval_run(conn, run_id, metrics)
        errors = repo.list_run_errors(conn, run_id)
        paths = write_run_artifacts(
            run_name=name,
            run_id=run_id,
            metrics=metrics,
            errors=errors,
            config=config,
            out_dir=out_dir,
        )
        return {
            "run_id": run_id,
            "name": name,
            "metrics": metrics,
            "errors": errors,
            "paths": {key: str(value) for key, value in paths.items()},
        }
    finally:
        conn.close()


def evaluate_existing(
    run_id: int,
    *,
    db_path: Optional[str | Path] = None,
    out_dir: Optional[Path] = None,
) -> dict[str, Any]:
    """Hitung ulang metrik/artefak untuk run yang sudah ada."""
    conn = get_connection(db_path)
    try:
        run = repo.get_eval_run(conn, run_id)
        if run is None:
            raise ValueError(f"Run {run_id} tidak ditemukan")
        metrics = evaluate_run(conn, run_id)
        repo.finish_eval_run(conn, run_id, metrics)
        errors = repo.list_run_errors(conn, run_id)
        config = json.loads(run.get("config_json") or "{}")
        config.setdefault("model", run["model"])
        config.setdefault("prompt_version", run["prompt_version"])
        config.setdefault("split", run["split"])
        config.setdefault("enrichment", "on" if run["enrichment"] else "off")
        paths = write_run_artifacts(
            run_name=run["name"],
            run_id=run_id,
            metrics=metrics,
            errors=errors,
            config=config,
            out_dir=out_dir,
        )
        return {
            "run_id": run_id,
            "name": run["name"],
            "metrics": metrics,
            "errors": errors,
            "paths": {key: str(value) for key, value in paths.items()},
        }
    finally:
        conn.close()


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="SOC Assistant - Evaluasi")
    parser.add_argument("--split", choices=["dev", "test"], default="test")
    parser.add_argument(
        "--provider",
        default=settings.LLM_PROVIDER,
        help="ollama (lokal) atau openai_compat (cloud)",
    )
    parser.add_argument("--model", default=None)
    parser.add_argument("--prompt-version", default=settings.PROMPT_VERSION)
    parser.add_argument("--enrichment", choices=["on", "off"], default=settings.ENRICHMENT)
    parser.add_argument("--name", default=None)
    parser.add_argument("--db", default=None)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--run-id", type=int, default=None, help="Evaluasi ulang run yang ada")
    args = parser.parse_args(argv)

    if args.run_id:
        output = evaluate_existing(args.run_id, db_path=args.db)
    else:
        output = run_evaluation(
            split=args.split,
            model=args.model or settings.default_model(args.provider),
            prompt_version=args.prompt_version,
            enrichment=args.enrichment,
            name=args.name,
            db_path=args.db,
            limit=args.limit,
            provider=args.provider,
        )

    metrics = output["metrics"]
    t1 = metrics["t1"]
    print(f"Run: {output['name']} (id={output['run_id']})")
    print(f"N: {metrics['n']}")
    print(
        f"T1: precision={t1['precision']:.4f} recall={t1['recall']:.4f} "
        f"f1={t1['f1']:.4f} accuracy={t1['accuracy']:.4f}"
    )
    print(f"T2 macro-F1: {metrics['t2']['macro_f1']:.4f}")
    print(f"Laporan: {output['paths']['report_md']}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
