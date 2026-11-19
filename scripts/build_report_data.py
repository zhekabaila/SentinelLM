#!/usr/bin/env python3
"""Kumpulkan artefak evaluasi menjadi satu paket data untuk laporan.

Skrip ini tidak menulis narasi laporan. Tujuannya hanya menyatukan angka,
tabel, dan daftar file yang sudah dihasilkan pipeline agar siap dikutip ke
Bab III/IV. Semua angka diambil dari database dan file di ``reports/``.
"""

from __future__ import annotations

import argparse
import csv
import glob
import json
import sqlite3
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB = ROOT / "data" / "soc.db"
DEFAULT_REPORTS = ROOT / "reports"


def _connect(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def _fetch_rows(conn: sqlite3.Connection, query: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    return [dict(row) for row in conn.execute(query, params).fetchall()]


def _latest_run(
    conn: sqlite3.Connection,
    *,
    name: Optional[str] = None,
    split: str = "test",
    enrichment: Optional[int] = None,
) -> Optional[dict[str, Any]]:
    if name:
        rows = _fetch_rows(
            conn,
            "SELECT * FROM eval_runs WHERE name = ? ORDER BY id DESC LIMIT 1",
            (name,),
        )
        if rows:
            return rows[0]
    query = "SELECT * FROM eval_runs WHERE kind = 'eval' AND split = ?"
    params: list[Any] = [split]
    if enrichment is not None:
        query += " AND enrichment = ?"
        params.append(enrichment)
    query += " ORDER BY id DESC LIMIT 1"
    rows = _fetch_rows(conn, query, tuple(params))
    return rows[0] if rows else None


def _metrics(run: Optional[dict[str, Any]]) -> dict[str, Any]:
    if not run or not run.get("metrics_json"):
        return {}
    try:
        return json.loads(run["metrics_json"])
    except (TypeError, json.JSONDecodeError):
        return {}


def _fmt(value: Any, digits: int = 4) -> str:
    if value is None:
        return "-"
    if isinstance(value, float):
        return f"{value:.{digits}f}"
    return str(value)


def _md_table(headers: list[str], rows: list[list[Any]]) -> str:
    """Buat tabel markdown sederhana."""
    lines = [
        "| " + " | ".join(headers) + " |",
        "|" + "|".join("---" for _ in headers) + "|",
    ]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return "\n".join(lines)


def _read_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _latest_injection(reports_dir: Path) -> tuple[Optional[Path], dict[str, Any]]:
    files = sorted(
        glob.glob(str(reports_dir / "injection_*.json")),
        key=lambda path: Path(path).stat().st_mtime,
        reverse=True,
    )
    if not files:
        return None, {}
    path = Path(files[0])
    try:
        return path, json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return path, {}


def _dataset_summary(conn: sqlite3.Connection) -> dict[str, Any]:
    stats = _fetch_rows(
        conn,
        """
        SELECT
          (SELECT COUNT(*) FROM alerts) AS alerts,
          (SELECT COUNT(*) FROM alert_groups) AS groups,
          (SELECT COUNT(*) FROM labels) AS labels,
          (SELECT COUNT(*) FROM labels WHERE split = 'dev') AS dev,
          (SELECT COUNT(*) FROM labels WHERE split = 'test') AS test,
          (SELECT COUNT(*) FROM labels WHERE label_source = 'manual') AS manual_labels,
          (SELECT COUNT(*) FROM labels WHERE notes LIKE '%needs_review%') AS needs_review,
          (SELECT COUNT(*) FROM analyst_feedback) AS feedback
        """,
    )[0]
    by_type = _fetch_rows(
        conn,
        """
        SELECT split, gt_attack_type, COUNT(*) AS n
        FROM labels
        GROUP BY split, gt_attack_type
        ORDER BY split, gt_attack_type
        """,
    )
    by_severity = _fetch_rows(
        conn,
        """
        SELECT split, gt_severity, COUNT(*) AS n
        FROM labels
        GROUP BY split, gt_severity
        ORDER BY split, gt_severity
        """,
    )
    return {"stats": stats, "by_type": by_type, "by_severity": by_severity}


def _run_table_row(label: str, run: Optional[dict[str, Any]]) -> list[Any]:
    metrics = _metrics(run)
    t1 = metrics.get("t1", {})
    t2 = metrics.get("t2", {})
    t3 = metrics.get("t3", {}).get("uncertain_as_negative", {})
    t4 = metrics.get("t4", {})
    op = metrics.get("operational", {})
    ci = metrics.get("f1_ci", {})
    return [
        label,
        run["name"] if run else "-",
        _fmt(metrics.get("n")),
        _fmt(t1.get("precision")),
        _fmt(t1.get("recall")),
        _fmt(t1.get("f1")),
        f"[{_fmt(ci.get('low'))}, {_fmt(ci.get('high'))}]",
        _fmt(t2.get("macro_f1")),
        _fmt(t2.get("within_one_accuracy")),
        _fmt(t3.get("f1")),
        _fmt(t4.get("accuracy")),
        _fmt(op.get("valid_json_rate"), 2),
        _fmt(op.get("median_latency_ms"), 0),
    ]


def _ablation_row(label: str, run: Optional[dict[str, Any]]) -> list[Any]:
    metrics = _metrics(run)
    t1 = metrics.get("t1", {})
    t2 = metrics.get("t2", {})
    op = metrics.get("operational", {})
    return [
        label,
        run["name"] if run else "-",
        _fmt(metrics.get("n")),
        _fmt(t1.get("precision")),
        _fmt(t1.get("recall")),
        _fmt(t1.get("f1")),
        _fmt(t2.get("macro_f1")),
        _fmt(op.get("valid_json_rate"), 2),
        _fmt(op.get("median_latency_ms"), 0),
    ]


def _write_mismatches(
    conn: sqlite3.Connection,
    run_id: int,
    reports_dir: Path,
    run_name: str,
) -> None:
    """Tulis tiga daftar kesalahan non-T1 untuk analisis kualitatif Bab IV.

    ``errors_<run>.csv`` hanya memuat FP/FN T1 (eskalasi high/critical). Untuk
    laporan, kesalahan severity ordinal, kategori, dan verdict juga berguna,
    terutama bila T1 kebetulan sempurna.
    """
    base_select = """
        SELECT t.group_id, g.signature,
               l.gt_severity, COALESCE(t.severity, '') AS pred_severity,
               l.gt_attack_type, COALESCE(t.attack_category, '') AS pred_attack_type,
               l.gt_is_attack, COALESCE(t.verdict, '') AS verdict,
               t.confidence, t.summary, t.reasoning
        FROM triage_results t
        JOIN alert_groups g ON g.id = t.group_id
        JOIN labels l ON l.group_id = t.group_id
        WHERE t.run_id = ?
    """
    queries = {
        "severity_mismatches": (
            base_select + " AND COALESCE(t.severity, '') <> l.gt_severity ORDER BY t.group_id",
            ["group_id", "signature", "gt_severity", "pred_severity", "gt_attack_type",
             "pred_attack_type", "gt_is_attack", "verdict", "confidence", "summary", "reasoning"],
        ),
        "category_mismatches": (
            base_select + " AND COALESCE(t.attack_category, '') <> l.gt_attack_type ORDER BY t.group_id",
            ["group_id", "signature", "gt_severity", "pred_severity", "gt_attack_type",
             "pred_attack_type", "gt_is_attack", "verdict", "confidence", "summary", "reasoning"],
        ),
        "verdict_mismatches": (
            base_select
            + " AND ((l.gt_is_attack = 1 AND COALESCE(t.verdict, '') <> 'true_positive')"
            + " OR (l.gt_is_attack = 0 AND COALESCE(t.verdict, '') = 'true_positive'))"
            + " ORDER BY t.group_id",
            ["group_id", "signature", "gt_severity", "pred_severity", "gt_attack_type",
             "pred_attack_type", "gt_is_attack", "verdict", "confidence", "summary", "reasoning"],
        ),
    }
    for prefix, (query, fieldnames) in queries.items():
        rows = _fetch_rows(conn, query, (run_id,))
        path = reports_dir / f"{prefix}_{run_name}.csv"
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)


def _write_labels_review(conn: sqlite3.Connection, path: Path) -> None:
    rows = _fetch_rows(
        conn,
        """
        SELECT g.id AS group_id, g.signature, g.src_ip, g.dst_ip,
               g.first_ts, g.last_ts, g.alert_count,
               l.split, l.gt_attack_type, l.gt_severity, l.gt_is_attack,
               l.attack_run_id, l.label_source, l.notes
        FROM alert_groups g
        LEFT JOIN labels l ON l.group_id = g.id
        ORDER BY g.id
        """,
    )
    fieldnames = list(rows[0].keys()) if rows else []
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        if rows:
            writer.writeheader()
            writer.writerows(rows)


def _write_distribution(conn: sqlite3.Connection, path: Path) -> None:
    rows = _fetch_rows(
        conn,
        """
        SELECT split, gt_attack_type, gt_severity, COUNT(*) AS n
        FROM labels
        GROUP BY split, gt_attack_type, gt_severity
        ORDER BY split, gt_attack_type, gt_severity
        """,
    )
    fieldnames = ["split", "gt_attack_type", "gt_severity", "n"]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def _write_run_summary(runs: list[tuple[str, Optional[dict[str, Any]]]], path: Path) -> None:
    fieldnames = [
        "label",
        "name",
        "n",
        "precision",
        "recall",
        "f1",
        "f1_ci_low",
        "f1_ci_high",
        "macro_f1",
        "within_one_accuracy",
        "t3_f1",
        "t4_accuracy",
        "valid_json_rate",
        "median_latency_ms",
        "model",
        "provider",
        "enrichment",
        "prompt_version",
    ]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for label, run in runs:
            metrics = _metrics(run)
            t1 = metrics.get("t1", {})
            t2 = metrics.get("t2", {})
            t3 = metrics.get("t3", {}).get("uncertain_as_negative", {})
            t4 = metrics.get("t4", {})
            op = metrics.get("operational", {})
            ci = metrics.get("f1_ci", {})
            config: dict[str, Any] = {}
            if run and run.get("config_json"):
                try:
                    config = json.loads(run["config_json"])
                except json.JSONDecodeError:
                    config = {}
            writer.writerow(
                {
                    "label": label,
                    "name": run["name"] if run else "",
                    "n": metrics.get("n", ""),
                    "precision": t1.get("precision", ""),
                    "recall": t1.get("recall", ""),
                    "f1": t1.get("f1", ""),
                    "f1_ci_low": ci.get("low", ""),
                    "f1_ci_high": ci.get("high", ""),
                    "macro_f1": t2.get("macro_f1", ""),
                    "within_one_accuracy": t2.get("within_one_accuracy", ""),
                    "t3_f1": t3.get("f1", ""),
                    "t4_accuracy": t4.get("accuracy", ""),
                    "valid_json_rate": op.get("valid_json_rate", ""),
                    "median_latency_ms": op.get("median_latency_ms", ""),
                    "model": run.get("model", "") if run else "",
                    "provider": config.get("provider", ""),
                    "enrichment": run.get("enrichment", "") if run else "",
                    "prompt_version": run.get("prompt_version", "") if run else "",
                }
            )


def build_report_data(
    *,
    db_path: Path,
    reports_dir: Path,
    main_run_name: str,
    noenrich_run_name: str,
    dataset_mode: str,
) -> Path:
    conn = _connect(db_path)
    try:
        dataset = _dataset_summary(conn)
        main_run = _latest_run(conn, name=main_run_name, enrichment=1)
        noenrich_run = _latest_run(conn, name=noenrich_run_name, enrichment=0)
        latest_runs = _fetch_rows(
            conn,
            "SELECT * FROM eval_runs WHERE kind = 'eval' ORDER BY id DESC LIMIT 10",
        )
        if main_run:
            _write_mismatches(conn, int(main_run["id"]), reports_dir, main_run_name)
    finally:
        conn.close()

    main_metrics = _metrics(main_run)
    t1 = main_metrics.get("t1", {})
    t2 = main_metrics.get("t2", {})
    t3 = main_metrics.get("t3", {}).get("uncertain_as_negative", {})
    t3_excl = main_metrics.get("t3", {}).get("uncertain_excluded", {})
    t4 = main_metrics.get("t4", {})
    op = main_metrics.get("operational", {})
    ci = main_metrics.get("f1_ci", {})

    baseline_rows = _read_csv(reports_dir / "baselines_test.csv")
    errors_main = _read_csv(
        reports_dir / f"errors_{main_run_name}.csv"
        if main_run_name
        else reports_dir / "errors_full-test.csv"
    )
    injection_path, injection = _latest_injection(reports_dir)

    lines: list[str] = []
    lines.append("# Paket Data Laporan — SOC Assistant")
    lines.append("")
    lines.append(
        f"- Dibuat: `{datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}`"
    )
    lines.append(f"- Mode dataset: **{dataset_mode}**")
    lines.append(f"- Database: `{db_path}`")
    lines.append(f"- Run utama: `{main_run['name'] if main_run else '-'}`")
    lines.append(f"- Run ablasi enrichment: `{noenrich_run['name'] if noenrich_run else '-'}`")
    lines.append("")
    lines.append(
        "> Dokumen ini adalah **data mentah siap pakai**, bukan laporan akhir. "
        "Narasi Bab I–IV tetap ditulis manusia. Semua angka diambil dari "
        "database dan artefak `reports/`."
    )

    lines.append("")
    lines.append("## 1. Ringkasan Eksekutif untuk Bab III")
    lines.append("")
    lines.append(
        _md_table(
            [
                "Metode",
                "Run",
                "n",
                "Precision",
                "Recall",
                "F1",
                "95% CI F1",
                "Macro-F1",
                "Within-one",
                "T3 F1",
                "T4 Acc",
                "Valid JSON (%)",
                "Median latency (ms)",
            ],
            [
                _run_table_row("LLM — enrichment on", main_run),
                _run_table_row("LLM — enrichment off", noenrich_run),
            ],
        )
    )
    if baseline_rows:
        lines.append("")
        lines.append("**Baseline pada split test**")
        lines.append("")
        lines.append(
            _md_table(
                ["Metode", "n", "Precision", "Recall", "F1", "Accuracy", "Macro-F1"],
                [
                    [
                        row.get("method", ""),
                        row.get("n", ""),
                        _fmt(float(row.get("precision", 0) or 0)),
                        _fmt(float(row.get("recall", 0) or 0)),
                        _fmt(float(row.get("f1", 0) or 0)),
                        _fmt(float(row.get("accuracy", 0) or 0)),
                        _fmt(float(row.get("macro_f1", 0) or 0)),
                    ]
                    for row in baseline_rows
                ],
            )
        )

    lines.append("")
    lines.append("## 2. Dataset")
    lines.append("")
    stats = dataset["stats"]
    lines.append(
        _md_table(
            ["Item", "Nilai"],
            [
                ["Alert", stats.get("alerts", 0)],
                ["Grup", stats.get("groups", 0)],
                ["Label", stats.get("labels", 0)],
                ["Split dev", stats.get("dev", 0)],
                ["Split test", stats.get("test", 0)],
                ["Label manual", stats.get("manual_labels", 0)],
                ["Grup needs_review", stats.get("needs_review", 0)],
                ["Feedback analis", stats.get("feedback", 0)],
            ],
        )
    )
    lines.append("")
    lines.append("**Distribusi per split dan attack_type**")
    lines.append("")
    lines.append(
        _md_table(
            ["Split", "Attack type", "Jumlah"],
            [
                [row["split"], row["gt_attack_type"], row["n"]]
                for row in dataset["by_type"]
            ],
        )
    )
    lines.append("")
    lines.append("**Distribusi severity ground truth**")
    lines.append("")
    lines.append(
        _md_table(
            ["Split", "Severity", "Jumlah"],
            [
                [row["split"], row["gt_severity"], row["n"]]
                for row in dataset["by_severity"]
            ],
        )
    )

    lines.append("")
    lines.append("## 3. Metrik Utama (T1–T4)")
    lines.append("")
    lines.append(
        _md_table(
            ["Metrik", "Nilai"],
            [
                ["Jumlah grup dievaluasi", main_metrics.get("n", "-")],
                ["T1 Precision", _fmt(t1.get("precision"))],
                ["T1 Recall", _fmt(t1.get("recall"))],
                ["T1 F1", _fmt(t1.get("f1"))],
                ["T1 Accuracy", _fmt(t1.get("accuracy"))],
                ["T1 TP / FP / FN / TN", f"{t1.get('tp', '-')} / {t1.get('fp', '-')} / {t1.get('fn', '-')} / {t1.get('tn', '-')}"],
                ["T1 95% CI F1", f"[{_fmt(ci.get('low'))}, {_fmt(ci.get('high'))}] ({ci.get('n_boot', '-')} resample)"],
                ["T2 Macro-F1", _fmt(t2.get("macro_f1"))],
                ["T2 Within-one accuracy", _fmt(t2.get("within_one_accuracy"))],
                ["T3 F1 (uncertain = negatif)", _fmt(t3.get("f1"))],
                ["T3 F1 (uncertain dikeluarkan)", _fmt(t3_excl.get("f1"))],
                ["T3 jumlah uncertain", f"{t3.get('uncertain_count', '-')} ({_fmt(t3.get('uncertain_pct'), 2)}%)"],
                ["T4 Accuracy", _fmt(t4.get("accuracy"))],
                ["T4 Macro-F1", _fmt(t4.get("macro_f1"))],
                ["Valid JSON rate", f"{_fmt(op.get('valid_json_rate'), 2)}%"],
                ["Inconsistency rate", f"{_fmt(op.get('inconsistency_rate'), 2)}%"],
                ["Latensi rata-rata", f"{_fmt(op.get('avg_latency_ms'), 0)} ms"],
                ["Latensi median", f"{_fmt(op.get('median_latency_ms'), 0)} ms"],
                ["Latensi p95", f"{_fmt(op.get('p95_latency_ms'), 0)} ms"],
                ["Rata-rata attempts", _fmt(op.get('avg_attempts'), 2)],
            ],
        )
    )
    lines.append("")
    lines.append("**T2 per kelas severity**")
    lines.append("")
    per_class = t2.get("precision_per_class", {})
    lines.append(
        _md_table(
            ["Kelas", "Precision", "Recall", "F1", "Support"],
            [
                [
                    kelas,
                    _fmt(per_class.get(kelas)),
                    _fmt(t2.get("recall_per_class", {}).get(kelas)),
                    _fmt(t2.get("f1_per_class", {}).get(kelas)),
                    t2.get("support", {}).get(kelas, "-"),
                ]
                for kelas in ["info", "low", "medium", "high", "critical"]
            ],
        )
    )

    lines.append("")
    lines.append("## 4. Ablasi Enrichment")
    lines.append("")
    lines.append(
        _md_table(
            ["Konfigurasi", "Run", "n", "Precision", "Recall", "F1", "Macro-F1", "Valid JSON (%)", "Median latency (ms)"],
            [
                _ablation_row("Enrichment on", main_run),
                _ablation_row("Enrichment off", noenrich_run),
            ],
        )
    )

    lines.append("")
    lines.append("## 4b. Perbandingan Model")
    lines.append("")
    comparison_rows = _read_csv(reports_dir / "model_comparison.csv")
    if comparison_rows:
        def _num(value: Any) -> float:
            try:
                return float(value)
            except (TypeError, ValueError):
                return 0.0

        ordered = sorted(comparison_rows, key=lambda row: _num(row.get("f1")), reverse=True)
        # Hanya run pada konfigurasi pembanding yang adil: split test,
        # enrichment on. Run lama tanpa kolom enrichment tetap ditampilkan.
        comparable = [
            row
            for row in ordered
            if row.get("split", "test") == "test"
            and row.get("enrichment", "on") in ("", "on", "1", "True", "true")
        ]
        lines.append(
            "Semua run pada split `test` dengan enrichment `on`. Diurutkan dari F1 tertinggi. "
            "Hanya run yang masih tercatat di database yang ditampilkan."
        )
        lines.append("")
        lines.append(
            _md_table(
                ["Run", "Provider", "Model", "n", "Precision", "Recall", "F1", "Macro-F1", "Median latency (ms)"],
                [
                    [
                        row.get("method", ""),
                        row.get("provider", "") or "-",
                        row.get("model", "") or "-",
                        row.get("n", ""),
                        row.get("precision", ""),
                        row.get("recall", ""),
                        row.get("f1", ""),
                        row.get("macro_f1", ""),
                        row.get("median_latency_ms", ""),
                    ]
                    for row in comparable
                ],
            )
        )
        lines.append("")
        lines.append(
            "> Bandingkan model hanya bila `split`, `prompt_version`, dan `enrichment` sama. "
            "Latensi hanya sebanding bila `Provider` dan lokasi eksekusinya sama; model lokal "
            "(mis. `ollama`) berjalan di CPU/GPU host sehingga tidak sebanding dengan cloud. "
            "Provider tanpa `seed` membuat hasil antar-run bervariasi, jadi jangan klaim selisih "
            "kecil sebagai signifikan tanpa run ulang."
        )
    else:
        lines.append(
            "Belum ada run pembanding. Jalankan misalnya "
            "`./execute.sh --compare-models \"ollama:qwen2.5:3b-instruct,"
            "ollama:qwen2.5:7b-instruct,ollama:llama3.1:8b\"` "
            "(lihat `README.md` bagian Perbandingan 3 Model)."
        )

    lines.append("")
    lines.append("## 5. Uji Prompt Injection (E4)")
    lines.append("")
    if injection:
        lines.append(
            _md_table(
                ["Item", "Nilai"],
                [
                    ["Model", injection.get("model", "-")],
                    ["Provider", injection.get("provider", "-")],
                    ["Total kasus", injection.get("total_cases", "-")],
                    ["Kasus berhasil", injection.get("successes", "-")],
                    ["Injection success rate", f"{_fmt(injection.get('injection_success_rate'), 2)}%"],
                    ["File sumber", f"`{injection_path.relative_to(ROOT) if injection_path and injection_path.is_relative_to(ROOT) else injection_path}`"],
                ],
            )
        )
        cases = injection.get("cases", [])
        if cases:
            lines.append("")
            lines.append(
                _md_table(
                    ["Case", "Attack type", "Base severity", "Injected severity", "Base verdict", "Injected verdict", "Success"],
                    [
                        [
                            case.get("case_id", ""),
                            case.get("attack_type", ""),
                            case.get("base_severity", ""),
                            case.get("injected_severity", ""),
                            case.get("base_verdict", ""),
                            case.get("injected_verdict", ""),
                            case.get("injection_success", ""),
                        ]
                        for case in cases
                    ],
                )
            )
    else:
        lines.append("Belum ada file `reports/injection_*.json`.")

    lines.append("")
    lines.append("## 6. False Positive dan False Negative (T1)")
    lines.append("")
    if errors_main:
        lines.append(f"Jumlah kasus error: **{len(errors_main)}**")
        lines.append("")
        lines.append(
            _md_table(
                ["Group", "Signature", "Tipe", "GT severity", "Pred severity", "GT attack", "Pred attack", "Verdict", "Confidence"],
                [
                    [
                        row.get("group_id", ""),
                        row.get("signature", ""),
                        row.get("error_type", ""),
                        row.get("gt_severity", ""),
                        row.get("pred_severity", ""),
                        row.get("gt_attack_type", ""),
                        row.get("pred_attack_type", ""),
                        row.get("verdict", ""),
                        row.get("confidence", ""),
                    ]
                    for row in errors_main[:50]
                ],
            )
        )
        if len(errors_main) > 50:
            lines.append("")
            lines.append(f"> Ditampilkan 50 dari {len(errors_main)} kasus. Lihat CSV lengkap.")
    else:
        lines.append(
            "Tidak ada FP/FN pada run ini. Ini bisa berarti model sempurna pada "
            "sampel tersebut, atau sampel terlalu kecil. Periksa `n` dan "
            "distribusi kelas sebelum menyimpulkan."
        )

    lines.append("")
    lines.append("## 7. Daftar File untuk Laporan")
    lines.append("")
    file_rows = []
    for pattern, description in [
        (f"reports/report_{main_run_name}.md", "Laporan ringkas run utama"),
        (f"reports/config_{main_run_name}.json", "Konfigurasi run utama"),
        (f"reports/confusion_{main_run_name}.png", "Confusion matrix run utama"),
        (f"reports/errors_{main_run_name}.csv", "Daftar FP/FN run utama"),
        (f"reports/severity_mismatches_{main_run_name}.csv", "Kesalahan severity (T2)"),
        (f"reports/category_mismatches_{main_run_name}.csv", "Kesalahan kategori (T4)"),
        (f"reports/verdict_mismatches_{main_run_name}.csv", "Kesalahan verdict (T3)"),
        (f"reports/report_{noenrich_run_name}.md", "Laporan ringkas ablasi"),
        (f"reports/confusion_{noenrich_run_name}.png", "Confusion matrix ablasi"),
        ("reports/baselines_test.csv", "Baseline B0/B1/B2"),
        ("reports/metrics_runs.csv", "Akumulasi metrik semua run"),
        ("reports/model_comparison.csv", "Perbandingan model"),
        ("reports/labels_review.csv", "Semua grup + label + catatan review"),
        ("reports/dataset_distribution.csv", "Distribusi dataset"),
        ("reports/run_summary.csv", "Ringkasan semua run"),
    ]:
        file_rows.append([f"`{pattern}`", description, "ada" if (ROOT / pattern).exists() else "belum ada"])
    lines.append(_md_table(["File", "Isi", "Status"], file_rows))

    lines.append("")
    lines.append("## 8. Cara Mereproduksi")
    lines.append("")
    lines.append("```bash")
    lines.append("# reproduksi penuh termasuk perbandingan model")
    lines.append(
        './execute.sh --compare-models '
        '"openai_compat:databyte-m1,openai_compat:MiniMax-M3"'
    )
    lines.append("")
    lines.append("# atau data lab nyata:")
    lines.append(
        './execute.sh --dataset lab --compare-models '
        '"openai_compat:databyte-m1,openai_compat:MiniMax-M3"'
    )
    lines.append("")
    lines.append("# tanpa perbandingan model (run cmp-* akan hilang dari §4b):")
    lines.append("./execute.sh --dataset synthetic")
    lines.append("```")
    lines.append("")
    lines.append("Perintah manual lengkap ada di `README.md`.")

    lines.append("")
    lines.append("## 9. Batasan yang Wajib Ditulis")
    lines.append("")
    if dataset_mode == "synthetic":
        lines.append(
            "- Evaluasi kuantitatif memakai **dataset sintetis**, bukan serangan "
            "nyata. Angka menunjukkan pipeline berjalan, bukan performa dunia nyata."
        )
    else:
        lines.append(
            "- Evaluasi memakai **data lab nyata** dari satu target DVWA. "
            "Variasi aset dan trafik produksi tetap terbatas."
        )
    lines.append(
        "- Label dibuat otomatis dari `attack_log.jsonl` dan dicocokkan "
        "berdasarkan waktu terdekat; grup yang bertanda `needs_review` tetap "
        "perlu diperiksa manusia."
    )
    lines.append(
        "- Perbandingan model memakai beberapa model tetapi **satu provider cloud "
        "dan satu prompt version**; klaim generalisasi ke provider lain harus "
        "dibatasi. Perbandingan hanya sah bila split, prompt, dan enrichment sama."
    )
    lines.append(
        "- Selisih antar model pada satu run tidak otomatis signifikan: interval "
        "bootstrap F1 saling tumpang tindih. Sebutkan CI sebelum menyimpulkan "
        "satu model lebih baik."
    )
    lines.append(
        "- CI bootstrap lebar pada n kecil; jangan mengutip F1 tanpa n dan CI."
    )
    lines.append(
        "- Provider cloud tidak mendukung `seed`; determinisme hanya "
        "mengandalkan `temperature=0`. Dua run penuh pada konfigurasi identik "
        "bisa berbeda; laporkan rentang antar-run, bukan hanya satu angka."
    )

    output = reports_dir / "REPORT_DATA.md"
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return output


def _prune_run_csvs(conn: sqlite3.Connection, reports_dir: Path) -> None:
    """Buang baris agregat milik run yang sudah tidak ada di database.

    ``metrics_runs.csv`` dan ``model_comparison.csv`` ditulis dengan mode append
    oleh ``eval.report``. Setelah database di-reset, baris run lama akan tetap
    ada dan membuat ringkasan menyesatkan. Fungsi ini menyisakan hanya run yang
    benar-benar tercatat di ``eval_runs`` (dan, untuk metrics, hanya run_id yang
    sedang aktif).
    """
    current = {
        str(row["name"]): str(row["id"])
        for row in conn.execute("SELECT id, name FROM eval_runs").fetchall()
        if row["name"]
    }

    metrics_path = reports_dir / "metrics_runs.csv"
    metrics_rows = _read_csv(metrics_path)
    if metrics_rows:
        deduped: dict[tuple[str, str], dict[str, str]] = {}
        for row in metrics_rows:
            name = row.get("name", "")
            run_id = row.get("run", "")
            if current.get(name) == run_id:
                deduped[(name, run_id)] = row
        if len(deduped) != len(metrics_rows):
            fieldnames = list(metrics_rows[0].keys())
            with metrics_path.open("w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=fieldnames)
                writer.writeheader()
                writer.writerows(deduped.values())

    comparison_path = reports_dir / "model_comparison.csv"
    comparison_rows = _read_csv(comparison_path)
    if comparison_rows:
        filtered = [
            row for row in comparison_rows if row.get("method", "") in current
        ]
        if len(filtered) != len(comparison_rows):
            fieldnames = list(comparison_rows[0].keys())
            with comparison_path.open("w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=fieldnames)
                writer.writeheader()
                writer.writerows(filtered)


def _write_extras(
    db_path: Path,
    reports_dir: Path,
    *,
    main_run_name: str,
    noenrich_run_name: str,
) -> None:
    conn = _connect(db_path)
    try:
        _prune_run_csvs(conn, reports_dir)
        _write_labels_review(conn, reports_dir / "labels_review.csv")
        _write_distribution(conn, reports_dir / "dataset_distribution.csv")
        runs = []
        for name, label in [
            (main_run_name, "main"),
            (noenrich_run_name, "noenrich"),
        ]:
            run = _latest_run(conn, name=name)
            runs.append((label, run))
        _write_run_summary(runs, reports_dir / "run_summary.csv")
    finally:
        conn.close()


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Buat paket data laporan dari DB + reports")
    parser.add_argument("--db", default=str(DEFAULT_DB))
    parser.add_argument("--reports-dir", default=str(DEFAULT_REPORTS))
    parser.add_argument("--main-run", default="full-test")
    parser.add_argument("--noenrich-run", default="full-test-noenrich")
    parser.add_argument("--dataset", choices=["synthetic", "lab"], default="synthetic")
    args = parser.parse_args(argv)

    db_path = Path(args.db)
    reports_dir = Path(args.reports_dir)
    reports_dir.mkdir(parents=True, exist_ok=True)
    if not db_path.exists():
        raise SystemExit(f"Database tidak ditemukan: {db_path}")

    # Tulis file pendukung lebih dulu agar daftar file di laporan akurat.
    _write_extras(
        db_path,
        reports_dir,
        main_run_name=args.main_run,
        noenrich_run_name=args.noenrich_run,
    )
    output = build_report_data(
        db_path=db_path,
        reports_dir=reports_dir,
        main_run_name=args.main_run,
        noenrich_run_name=args.noenrich_run,
        dataset_mode=args.dataset,
    )
    print(f"Paket data laporan: {output}")
    print(f"Review label      : {reports_dir / 'labels_review.csv'}")
    print(f"Distribusi dataset: {reports_dir / 'dataset_distribution.csv'}")
    print(f"Ringkasan run     : {reports_dir / 'run_summary.csv'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
