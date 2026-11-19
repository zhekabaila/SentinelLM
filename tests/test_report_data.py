"""Test pemangkasan CSV agregat oleh scripts/build_report_data.py.

`metrics_runs.csv` dan `model_comparison.csv` ditulis dengan mode append, jadi
setelah database di-reset baris run lama bisa tertinggal dan membuat ringkasan
laporan menyesatkan. Fungsi `_prune_run_csvs` harus menyisakan hanya run yang
benar-benar ada di tabel `eval_runs`.
"""

from __future__ import annotations

import csv
import sqlite3

from scripts.build_report_data import _prune_run_csvs


def write_csv(path, fieldnames, rows):
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def read_csv(path):
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def make_conn():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE eval_runs (id INTEGER PRIMARY KEY, name TEXT)")
    conn.executemany(
        "INSERT INTO eval_runs (id, name) VALUES (?, ?)",
        [(5, "full-test"), (6, "full-test-noenrich")],
    )
    conn.commit()
    return conn


def test_prune_metrics_keeps_only_current_run_rows(tmp_path):
    write_csv(
        tmp_path / "metrics_runs.csv",
        ["run", "name", "f1"],
        [
            # run_id 5 = run aktif, harus dipertahankan
            {"run": "5", "name": "full-test", "f1": "0.8"},
            # nama sama tetapi run_id lama, harus dibuang
            {"run": "1", "name": "full-test", "f1": "0.9"},
            # run yang sudah tidak ada di database, harus dibuang
            {"run": "2", "name": "smoke-eval", "f1": "0.0"},
            # run ablasi aktif, harus dipertahankan
            {"run": "6", "name": "full-test-noenrich", "f1": "0.5"},
        ],
    )

    _prune_run_csvs(make_conn(), tmp_path)

    rows = read_csv(tmp_path / "metrics_runs.csv")
    assert [(row["run"], row["name"]) for row in rows] == [
        ("5", "full-test"),
        ("6", "full-test-noenrich"),
    ]


def test_prune_model_comparison_drops_removed_runs(tmp_path):
    write_csv(
        tmp_path / "model_comparison.csv",
        ["method", "n", "f1"],
        [
            {"method": "full-test", "n": "110", "f1": "0.8"},
            {"method": "pilot-dev", "n": "7", "f1": "0.6"},
        ],
    )

    _prune_run_csvs(make_conn(), tmp_path)

    rows = read_csv(tmp_path / "model_comparison.csv")
    assert [row["method"] for row in rows] == ["full-test"]


def test_prune_is_noop_without_csv_files(tmp_path):
    """Tidak boleh membuat file baru atau melempar error bila CSV belum ada."""
    _prune_run_csvs(make_conn(), tmp_path)

    assert not (tmp_path / "metrics_runs.csv").exists()
    assert not (tmp_path / "model_comparison.csv").exists()
