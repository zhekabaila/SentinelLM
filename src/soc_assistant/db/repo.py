"""Fungsi akses database yang dipakai CLI, API, dashboard, dan evaluasi."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from typing import Any, Iterable, Optional

SEVERITY_ORDER = ["info", "low", "medium", "high", "critical"]


def _row_to_dict(row: Optional[sqlite3.Row]) -> Optional[dict[str, Any]]:
    return None if row is None else dict(row)


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


# ---------------------------------------------------------------------------
# Groups dan labels
# ---------------------------------------------------------------------------

def get_group(conn: sqlite3.Connection, group_id: int) -> Optional[dict[str, Any]]:
    row = conn.execute("SELECT * FROM alert_groups WHERE id = ?", (group_id,)).fetchone()
    return _row_to_dict(row)


def get_group_alerts(conn: sqlite3.Connection, group_id: int) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM alerts WHERE group_id = ? ORDER BY ts, id", (group_id,)
    ).fetchall()
    return [dict(row) for row in rows]


def get_label(conn: sqlite3.Connection, group_id: int) -> Optional[dict[str, Any]]:
    row = conn.execute("SELECT * FROM labels WHERE group_id = ?", (group_id,)).fetchone()
    return _row_to_dict(row)


def latest_triage(conn: sqlite3.Connection, group_id: int) -> Optional[dict[str, Any]]:
    row = conn.execute(
        """SELECT t.*, r.name AS run_name, r.model, r.prompt_version, r.enrichment,
                  r.kind AS run_kind
           FROM triage_results t
           JOIN eval_runs r ON r.id = t.run_id
           WHERE t.group_id = ?
           ORDER BY t.id DESC LIMIT 1""",
        (group_id,),
    ).fetchone()
    result = _row_to_dict(row)
    if result:
        for key in ("recommended_actions", "indicators"):
            try:
                result[key] = json.loads(result.get(key) or "[]")
            except json.JSONDecodeError:
                result[key] = []
    return result


def list_groups(
    conn: sqlite3.Connection,
    *,
    status: Optional[str] = None,
    severity: Optional[str] = None,
    since: Optional[str] = None,
    until: Optional[str] = None,
    limit: int = 200,
    offset: int = 0,
) -> list[dict[str, Any]]:
    """Daftar grup dengan label dan hasil triase terakhir."""
    params: list[Any] = []
    where: list[str] = []
    if severity:
        where.append("t.severity = ?")
        params.append(severity)
    if since:
        where.append("g.last_ts >= ?")
        params.append(since)
    if until:
        where.append("g.first_ts <= ?")
        params.append(until)
    if status == "unlabeled":
        where.append("l.group_id IS NULL")
    elif status == "labeled":
        where.append("l.group_id IS NOT NULL")
    elif status == "untriaged":
        where.append("t.id IS NULL")
    elif status == "triaged":
        where.append("t.id IS NOT NULL")

    where_sql = ("WHERE " + " AND ".join(where)) if where else ""
    params.extend([limit, offset])
    rows = conn.execute(
        f"""SELECT g.*,
                   l.gt_is_attack, l.gt_attack_type, l.gt_severity,
                   l.label_source, l.split, l.notes AS label_notes,
                   t.id AS triage_result_id, t.verdict, t.severity AS triage_severity,
                   t.attack_category, t.confidence,
                   t.valid_json, t.inconsistent, t.latency_ms, t.created_at AS triaged_at
            FROM alert_groups g
            LEFT JOIN labels l ON l.group_id = g.id
            LEFT JOIN triage_results t ON t.id = (
                SELECT id FROM triage_results WHERE group_id = g.id ORDER BY id DESC LIMIT 1
            )
            {where_sql}
            ORDER BY COALESCE(t.severity, 'info') DESC, g.last_ts DESC
            LIMIT ? OFFSET ?""",
        params,
    ).fetchall()
    return [dict(row) for row in rows]


def groups_for_split(conn: sqlite3.Connection, split: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        """SELECT g.*, l.gt_is_attack, l.gt_attack_type, l.gt_severity,
                  l.label_source, l.split
           FROM alert_groups g
           JOIN labels l ON l.group_id = g.id
           WHERE l.split = ?
           ORDER BY g.id""",
        (split,),
    ).fetchall()
    return [dict(row) for row in rows]


# ---------------------------------------------------------------------------
# Eval runs dan triage results
# ---------------------------------------------------------------------------

def create_eval_run(
    conn: sqlite3.Connection,
    *,
    name: str,
    kind: str,
    model: str,
    prompt_version: str,
    enrichment: bool,
    split: Optional[str],
    config: Optional[dict[str, Any]] = None,
) -> int:
    cur = conn.execute(
        """INSERT INTO eval_runs
           (name, kind, model, prompt_version, enrichment, split, config_json)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (
            name,
            kind,
            model,
            prompt_version,
            1 if enrichment else 0,
            split,
            json.dumps(config or {}, ensure_ascii=False),
        ),
    )
    conn.commit()
    return int(cur.lastrowid)


def finish_eval_run(
    conn: sqlite3.Connection, run_id: int, metrics: Optional[dict[str, Any]] = None
) -> None:
    conn.execute(
        "UPDATE eval_runs SET finished_at = ?, metrics_json = ? WHERE id = ?",
        (utc_now(), json.dumps(metrics or {}, ensure_ascii=False), run_id),
    )
    conn.commit()


def list_eval_runs(conn: sqlite3.Connection, limit: int = 100) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM eval_runs ORDER BY id DESC LIMIT ?", (limit,)
    ).fetchall()
    return [dict(row) for row in rows]


def get_eval_run(conn: sqlite3.Connection, run_id: int) -> Optional[dict[str, Any]]:
    row = conn.execute("SELECT * FROM eval_runs WHERE id = ?", (run_id,)).fetchone()
    result = _row_to_dict(row)
    if result and result.get("metrics_json"):
        try:
            result["metrics"] = json.loads(result["metrics_json"])
        except json.JSONDecodeError:
            result["metrics"] = {}
    return result


def insert_triage_result(
    conn: sqlite3.Connection,
    *,
    group_id: int,
    run_id: int,
    result: dict[str, Any],
) -> int:
    """Simpan hasil triase. Hasil tidak pernah di-overwrite (UNIQUE group+run)."""
    cur = conn.execute(
        """INSERT INTO triage_results
           (group_id, run_id, verdict, severity, attack_category, confidence,
            summary, reasoning, recommended_actions, indicators, valid_json,
            attempts, inconsistent, raw_response, latency_ms)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            group_id,
            run_id,
            result.get("verdict"),
            result.get("severity"),
            result.get("attack_category"),
            result.get("confidence"),
            result.get("summary"),
            result.get("reasoning"),
            json.dumps(result.get("recommended_actions") or [], ensure_ascii=False),
            json.dumps(result.get("indicators") or [], ensure_ascii=False),
            int(result.get("valid_json", 0)),
            int(result.get("attempts", 1)),
            int(result.get("inconsistent", 0)),
            result.get("raw_response") or "",
            int(result.get("latency_ms", 0) or 0),
        ),
    )
    conn.commit()
    return int(cur.lastrowid)


def get_triage_result(conn: sqlite3.Connection, result_id: int) -> Optional[dict[str, Any]]:
    row = conn.execute("SELECT * FROM triage_results WHERE id = ?", (result_id,)).fetchone()
    return _row_to_dict(row)


def find_cached_triage(
    conn: sqlite3.Connection,
    *,
    group_id: int,
    model: str,
    prompt_version: str,
    enrichment: bool,
) -> Optional[dict[str, Any]]:
    row = conn.execute(
        """SELECT t.*, r.id AS run_id, r.name AS run_name
           FROM triage_results t
           JOIN eval_runs r ON r.id = t.run_id
           WHERE t.group_id = ? AND r.kind = 'live' AND r.model = ?
             AND r.prompt_version = ? AND r.enrichment = ?
           ORDER BY t.id DESC LIMIT 1""",
        (group_id, model, prompt_version, 1 if enrichment else 0),
    ).fetchone()
    return _row_to_dict(row)


def triage_rows_for_run(conn: sqlite3.Connection, run_id: int) -> list[dict[str, Any]]:
    rows = conn.execute(
        """SELECT t.*, g.signature, g.src_ip, g.dst_ip, g.first_ts, g.last_ts,
                  g.alert_count, l.gt_is_attack, l.gt_attack_type, l.gt_severity
           FROM triage_results t
           JOIN alert_groups g ON g.id = t.group_id
           LEFT JOIN labels l ON l.group_id = t.group_id
           WHERE t.run_id = ?
           ORDER BY t.group_id""",
        (run_id,),
    ).fetchall()
    return [dict(row) for row in rows]


def list_run_errors(
    conn: sqlite3.Connection, run_id: int, limit: int = 500
) -> list[dict[str, Any]]:
    """Daftar FP/FN T1 (eskalasi) untuk satu run."""
    rows = conn.execute(
        """SELECT t.group_id, g.signature, g.src_ip, g.dst_ip,
                  l.gt_severity, t.severity AS pred_severity,
                  l.gt_attack_type, t.attack_category AS pred_attack_type,
                  t.verdict, t.confidence, t.summary, t.reasoning,
                  CASE
                    WHEN l.gt_severity IN ('high','critical')
                         AND COALESCE(t.severity,'') NOT IN ('high','critical')
                    THEN 'FN'
                    WHEN l.gt_severity NOT IN ('high','critical')
                         AND t.severity IN ('high','critical')
                    THEN 'FP'
                  END AS error_type
           FROM triage_results t
           JOIN alert_groups g ON g.id = t.group_id
           JOIN labels l ON l.group_id = t.group_id
           WHERE t.run_id = ?
             AND ( (l.gt_severity IN ('high','critical')
                    AND COALESCE(t.severity,'') NOT IN ('high','critical'))
                OR (l.gt_severity NOT IN ('high','critical')
                    AND t.severity IN ('high','critical')) )
           ORDER BY error_type, t.confidence DESC
           LIMIT ?""",
        (run_id, limit),
    ).fetchall()
    return [dict(row) for row in rows]


# ---------------------------------------------------------------------------
# Feedback dan statistik
# ---------------------------------------------------------------------------

def insert_feedback(
    conn: sqlite3.Connection,
    *,
    triage_result_id: int,
    is_correct: bool,
    correct_severity: Optional[str] = None,
    comment: Optional[str] = None,
) -> int:
    cur = conn.execute(
        """INSERT INTO analyst_feedback
           (triage_result_id, is_correct, correct_severity, comment)
           VALUES (?, ?, ?, ?)""",
        (triage_result_id, 1 if is_correct else 0, correct_severity, comment),
    )
    conn.commit()
    return int(cur.lastrowid)


def feedback_for_triage(conn: sqlite3.Connection, triage_result_id: int) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM analyst_feedback WHERE triage_result_id = ? ORDER BY id",
        (triage_result_id,),
    ).fetchall()
    return [dict(row) for row in rows]


def stats(conn: sqlite3.Connection) -> dict[str, Any]:
    def scalar(sql: str, params: Iterable[Any] = ()) -> Any:
        row = conn.execute(sql, tuple(params)).fetchone()
        return None if row is None else row[0]

    split_rows = conn.execute(
        "SELECT split, COUNT(*) AS n FROM labels GROUP BY split"
    ).fetchall()
    severity_rows = conn.execute(
        "SELECT gt_severity, COUNT(*) AS n FROM labels GROUP BY gt_severity"
    ).fetchall()
    triage_severity_rows = conn.execute(
        "SELECT severity, COUNT(*) AS n FROM triage_results GROUP BY severity"
    ).fetchall()
    return {
        "alerts": scalar("SELECT COUNT(*) FROM alerts") or 0,
        "groups": scalar("SELECT COUNT(*) FROM alert_groups") or 0,
        "labels": scalar("SELECT COUNT(*) FROM labels") or 0,
        "unlabeled_groups": scalar(
            "SELECT COUNT(*) FROM alert_groups g LEFT JOIN labels l ON l.group_id=g.id WHERE l.group_id IS NULL"
        )
        or 0,
        "triage_results": scalar("SELECT COUNT(*) FROM triage_results") or 0,
        "eval_runs": scalar("SELECT COUNT(*) FROM eval_runs") or 0,
        "feedback": scalar("SELECT COUNT(*) FROM analyst_feedback") or 0,
        "split_distribution": {row["split"]: row["n"] for row in split_rows},
        "label_severity_distribution": {row["gt_severity"]: row["n"] for row in severity_rows},
        "triage_severity_distribution": {
            row["severity"] or "invalid": row["n"] for row in triage_severity_rows
        },
    }
