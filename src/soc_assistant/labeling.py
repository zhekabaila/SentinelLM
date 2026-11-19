"""Pelabelan otomatis dari attack_log.jsonl dan pembagian split dev/test."""

from __future__ import annotations

import json
import random
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Iterable, Optional

from soc_assistant.config import settings
from soc_assistant.db.schema import get_meta, set_meta

# Skenario injeksi dipetakan ke kategori serangan dasarnya.
ATTACK_TYPE_ALIASES = {"prompt_injection": "web_sqli"}
VALID_SPLITS = {"dev", "test"}


def _parse_ts(value: Any) -> Optional[datetime]:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        return None


def _canonical_attack_type(value: str) -> str:
    return ATTACK_TYPE_ALIASES.get(value, value or "benign")


def load_attack_log(path: Path | str) -> list[dict[str, Any]]:
    """Baca attack_log.jsonl (satu objek JSON per baris)."""
    runs: list[dict[str, Any]] = []
    for line_no, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        try:
            runs.append(json.loads(line))
        except json.JSONDecodeError as exc:
            raise ValueError(f"Baris attack_log tidak valid ({line_no}): {exc}") from exc
    return runs


def _seconds_outside(ts: datetime, start: datetime, end: datetime) -> float:
    """Jarak (detik) dari ``ts`` ke interval ``[start, end]``; 0 bila di dalam."""
    if ts < start:
        return (start - ts).total_seconds()
    if ts > end:
        return (ts - end).total_seconds()
    return 0.0


def _overlap_seconds(
    left_start: datetime,
    left_end: datetime,
    right_start: datetime,
    right_end: datetime,
) -> float:
    """Lama irisan dua interval dalam detik; 0 bila tidak beririsan."""
    start = max(left_start, right_start)
    end = min(left_end, right_end)
    return max(0.0, (end - start).total_seconds())


def _match_runs(
    group: dict[str, Any],
    runs: Iterable[dict[str, Any]],
    *,
    before_seconds: int = 2,
    after_seconds: int = 5,
) -> list[dict[str, Any]]:
    """Cocokkan grup ke run serangan, terdekat lebih dulu.

    Jendela toleransi saja tidak cukup: skrip serangan yang dijalankan
    berdekatan (mis. SQLi lalu XSS dalam hitungan detik) membuat beberapa run
    sama-sama "cocok". Karena itu kandidat diurutkan berdasarkan jarak waktu
    dari ``first_ts`` grup ke interval run, lalu irisan interval, lalu waktu
    mulai. Dengan begitu alert login dari skrip XSS tidak salah dianggap milik
    run SQLi yang sudah selesai beberapa detik sebelumnya.
    """
    first_ts = _parse_ts(group.get("first_ts"))
    last_ts = _parse_ts(group.get("last_ts")) or first_ts
    if first_ts is None:
        return []

    candidates: list[tuple[float, float, datetime, dict[str, Any]]] = []
    for run in runs:
        if run.get("src_ip") != group.get("src_ip"):
            continue
        if run.get("dst_ip") and run.get("dst_ip") != group.get("dst_ip"):
            continue
        start = _parse_ts(run.get("start_ts"))
        end = _parse_ts(run.get("end_ts"))
        if start is None or end is None:
            continue
        window_start = start - timedelta(seconds=before_seconds)
        window_end = end + timedelta(seconds=after_seconds)
        if not (window_start <= first_ts <= window_end):
            continue
        distance = _seconds_outside(first_ts, start, end)
        overlap = _overlap_seconds(first_ts, last_ts, start, end)
        candidates.append((distance, -overlap, start, run))

    candidates.sort(key=lambda item: (item[0], item[1], item[2]))
    return [item[3] for item in candidates]


def label_groups(
    conn,
    attack_log_path: Path | str,
    *,
    before_seconds: int = 2,
    after_seconds: int = 5,
) -> dict[str, Any]:
    """Beri label setiap grup. Label manual tidak pernah ditimpa."""
    runs = load_attack_log(attack_log_path)
    groups = [
        dict(row)
        for row in conn.execute(
            """SELECT id, src_ip, dst_ip, first_ts, last_ts, signature_id
               FROM alert_groups ORDER BY id"""
        ).fetchall()
    ]
    existing = {
        row["group_id"]: dict(row)
        for row in conn.execute("SELECT * FROM labels").fetchall()
    }

    stats = {
        "groups": len(groups),
        "labeled": 0,
        "skipped_existing": 0,
        "needs_review": 0,
        "unmatched": 0,
    }

    for group in groups:
        group_id = int(group["id"])
        if group_id in existing:
            stats["skipped_existing"] += 1
            continue

        matches = _match_runs(
            group, runs, before_seconds=before_seconds, after_seconds=after_seconds
        )
        notes_parts: list[str] = []
        if matches:
            # _match_runs sudah mengurutkan kandidat: paling dekat secara waktu
            # lebih dulu, lalu irisan interval terbesar.
            run = matches[0]
            attack_type = _canonical_attack_type(run.get("attack_type", "benign"))
            severity = run.get("expected_severity") or "info"
            gt_is_attack = 0 if attack_type == "benign" else 1
            notes_parts.append(f"otomatis dari run {run.get('run_id', '')}")
            if attack_type == "benign":
                notes_parts.append("trafik benign")
            distinct_runs = {r.get("run_id") for r in matches}
            if len(distinct_runs) > 1:
                notes_parts.append(
                    "needs_review: cocok dengan >1 run; dipilih run terdekat "
                    f"{run.get('run_id')}"
                )
                stats["needs_review"] += 1
            run_id = run.get("run_id")
        else:
            attack_type = "benign"
            severity = "info"
            gt_is_attack = 0
            run_id = None
            notes_parts.append("tidak cocok dengan attack_log; needs_review")
            stats["needs_review"] += 1
            stats["unmatched"] += 1

        conn.execute(
            """INSERT INTO labels
               (group_id, gt_is_attack, gt_attack_type, gt_severity,
                label_source, attack_run_id, split, notes)
               VALUES (?, ?, ?, ?, 'auto', ?, 'dev', ?)""",
            (
                group_id,
                gt_is_attack,
                attack_type,
                severity,
                run_id,
                "; ".join(notes_parts),
            ),
        )
        stats["labeled"] += 1

    conn.commit()
    return stats


def assign_splits(
    conn,
    *,
    dev_ratio: Optional[float] = None,
    seed: Optional[int] = None,
    force: bool = False,
) -> dict[str, Any]:
    """Bagi label ke dev/test secara stratified per ``gt_attack_type``.

    Split dibekukan setelah dijalankan: pemanggilan berikutnya tidak mengubah
    apa pun kecuali ``force=True``.
    """
    ratio = settings.SPLIT_DEV_RATIO if dev_ratio is None else dev_ratio
    split_seed = settings.SPLIT_SEED if seed is None else seed

    if not force and get_meta(conn, "split_frozen") == "1":
        return {
            "skipped": True,
            "reason": "split sudah dibekukan",
            "seed": get_meta(conn, "split_seed"),
        }

    rows = [
        dict(row)
        for row in conn.execute(
            "SELECT group_id, gt_attack_type FROM labels ORDER BY group_id"
        ).fetchall()
    ]
    by_type: dict[str, list[int]] = defaultdict(list)
    for row in rows:
        by_type[row["gt_attack_type"]].append(int(row["group_id"]))

    assignments: dict[int, str] = {}
    for attack_type, group_ids in sorted(by_type.items()):
        shuffled = sorted(group_ids)
        random.Random(f"{split_seed}:{attack_type}").shuffle(shuffled)
        n = len(shuffled)
        if n >= 2:
            n_dev = int(round(n * ratio))
            n_dev = min(max(1, n_dev), n - 1)
        else:
            n_dev = n
        for index, group_id in enumerate(shuffled):
            assignments[group_id] = "dev" if index < n_dev else "test"

    conn.executemany(
        "UPDATE labels SET split = ?, updated_at = strftime('%Y-%m-%dT%H:%M:%fZ','now') "
        "WHERE group_id = ?",
        [(split, group_id) for group_id, split in assignments.items()],
    )
    set_meta(conn, "split_seed", str(split_seed))
    set_meta(conn, "split_dev_ratio", str(ratio))
    set_meta(conn, "split_frozen", "1")
    conn.commit()

    distribution: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for group_id, split in assignments.items():
        attack_type = next(
            row["gt_attack_type"] for row in rows if int(row["group_id"]) == group_id
        )
        distribution[attack_type][split] += 1

    return {
        "skipped": False,
        "seed": split_seed,
        "dev_ratio": ratio,
        "total": len(assignments),
        "dev": sum(1 for split in assignments.values() if split == "dev"),
        "test": sum(1 for split in assignments.values() if split == "test"),
        "distribution": {k: dict(v) for k, v in distribution.items()},
    }
