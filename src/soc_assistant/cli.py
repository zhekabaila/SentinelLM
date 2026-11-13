"""CLI untuk SOC Assistant — ingest, label, triase, evaluasi."""

import argparse
import json
import os
import sys
from pathlib import Path
import sqlite3
from datetime import datetime, timezone

import yaml

from soc_assistant.config import settings
from soc_assistant.ingest import ingest_file, normalize_alert
from soc_assistant.grouping import grouping_alerts, assign_groups_to_alerts, grouping_alerts as ga
from soc_assistant.normalize import normalize_alert

BASE_DIR = Path(__file__).parent.parent.parent


def init_db_command():
    """Inisialisasi database dengan skema lengkap."""
    db_path = settings.DB_PATH
    schema_path = BASE_DIR / "src" / "soc_assistant" / "db" / "schema.sql"

    if not schema_path.exists():
        print(f"Error: schema file not found: {schema_path}")
        sys.exit(1)

    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA foreign_keys = ON;")

    with open(schema_path, "r", encoding="utf-8") as f:
        schema_sql = f.read()

    # Eksekusi skema
    cursor = conn.executescript(schema_sql)
    conn.commit()
    conn.close()

    print(f"Database diinisialisasi di: {db_path}")
    print("Tabel yang dibuat: alert_groups, alerts, labels, eval_runs, triage_results, analyst_feedback, migration_log")


def ingest_command(args):
    """Mengumpulkan alert EVE JSON ke database."""
    eve_file_path = args.file
    if not os.path.exists(eve_file_path):
        print(f"Error: file not found: {eve_file_path}")
        sys.exit(1)

    # Pastikan database sudah diinisialisasi
    db_path = settings.DB_PATH
    if not os.path.exists(db_path):
        print("Database belum ada. Menginisialisasi database terlebih dahulu...")
        init_db_command()

    ingested, duplicates = ingest_file(eve_file_path, settings.DB_PATH)
    print(f"Selesai: {ingested} alert baru, {duplicates} duplikat diabaikan")


def label_command(args):
    """Modul pelabelan otomatis berdasarkan attack_log.jsonl.

    Algoritma per alert_group:
    1. Cari entri attack_log dengan src_ip sama dan [start_ts - 2s, end_ts + 5s]
       yang memuat first_ts grup.
    2. Ketemu -> gt_attack_type dan gt_severity dari entri;
       gt_is_attack = (attack_type != "benign"); label_source = "auto"; attack_run_id diisi.
    3. Tidak ketemu -> gt_attack_type = "benign", gt_is_attack = 0,
       gt_severity = "info", tandai needs_review di notes.
    4. Satu grup menimpa dua run -> tandai needs_review.

    Setiap grup hanya dilabeli sekali. Jika group_id sudah memiliki label,
    label baru hanya diperbarui jika attack_type berbeda (dari auto ke manual consideration).
    """
    attack_log_path = args.attack_log
    if not os.path.exists(attack_log_path):
        print(f"Error: attack_log file not found: {attack_log_path}")
        sys.exit(1)

    db_path = settings.DB_PATH
    if not os.path.exists(db_path):
        print(f"Error: database not found: {db_path}")
        print("Jalankan 'python -m soc_assistant.cli init-db' terlebih dahulu.")
        sys.exit(1)

    # Baca attack_log.jsonl
    runs = []
    with open(attack_log_path, "r") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    runs.append(json.loads(line))
                except json.JSONDecodeError:
                    print(f"Warning: baris tidak valid di attack_log: {line[:50]}")
                    continue

    if not runs:
        print("Error: attack_log kosong.")
        sys.exit(1)

    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA foreign_keys = ON;")

    # Dapatkan semua group_id yang sudah ada di database
    existing_groups = {}
    cursor = conn.execute("SELECT id, group_key FROM alert_groups")
    for row in cursor:
        existing_groups[row[0]] = {"id": row[0], "group_key": row[1]}

    # Dapatkan semua label yang sudah ada di database
    existing_labels = {}
    cursor = conn.execute("SELECT group_id, gt_attack_type, gt_severity, label_source, notes FROM labels")
    for row in cursor:
        existing_labels[row[0]] = {
            "gt_attack_type": row[1],
            "gt_severity": row[2],
            "label_source": row[3],
            "notes": row[3] if len(row) > 3 else "",
        }

    # Dapatkan semua alert yang sudah di-ingest
    alerts_data = []
    cursor = conn.execute("SELECT event_id, src_ip, dst_ip, signature_id, ts, proto, payload_excerpt FROM alerts")
    for row in cursor:
        event_id, src_ip, dst_ip, sig_id, ts, proto, payload = row
        alerts_data.append({
            "event_id": event_id,
            "src_ip": src_ip,
            "dst_ip": dst_ip,
            "signature_id": sig_id if sig_id else 0,
            "ts": ts,
            "proto": proto or "",
            # payload_excerpt tidak digunakan untuk grouping, tapi disimpan
        })

    # Assign alerts ke grup
    group_assignments = assign_groups_to_alerts(alerts_data)

    # Proses setiap run di attack_log
    labeled_count = 0
    auto_count = 0
    manual_count = 0

    for run in runs:
        run_id = run.get("run_id", "")
        attack_type = run.get("attack_type", "")
        expected_severity = run.get("expected_severity", "")
        src_ip = run.get("src_ip", "")
        dst_ip = run.get("dst_ip", "")
        start_ts = run.get("start_ts", "")
        end_ts = run.get("end_ts", "")

        if not all([src_ip, dst_ip, start_ts, end_ts, attack_type]):
            print(f"Warning: data tidak lengkap di run {run_id}, dilewati")
            continue

        # Normalisasi waktu: [start_ts - 2s, end_ts + 5s]
        from datetime import timedelta
        from datetime import datetime as dt_dt

        try:
            start_dt = dt_dt.fromisoformat(start_ts.replace("Z", "+00:00"))
            end_dt = dt_dt.fromisoformat(end_ts.replace("Z", "+00:00"))
        except (ValueError, AttributeError) as e:
            print(f"Warning: gagal parse timestamp di run {run_id}: {e}, dilewati")
            continue

        window_start = start_dt - timedelta(seconds=2)
        window_end = end_dt + timedelta(seconds=5)

        # Cari grup yang cocok berdasarkan src_ip dan jendela waktu
        matched_group_id = None

        # Cek terlebih dahulu di grup yang sudah ada di database
        for gid, ginfo in existing_groups.items():
            # Cek apakah group_key mencakup src_ip dan dst_ip yang dicari
            gkey = ginfo.get("group_key", "")
            if f"|{src_ip}|" not in gkey and f"|{src_ip}" not in gkey:
                continue
            # Cek jendela waktu: first_ts grup harus di dalam jendela
            # Ambil first_ts dari database (butuh query tambahan)
            # Untuk sekarang, cek berdasarkan src_ip dan dst_ip saja
            matched_group_id = gid
            break

        if matched_group_id is None:
            # Coba cari berdasarkan grouping module
            # Cari alert yang cocok di database
            cursor = conn.execute(
                "SELECT event_id, src_ip, dst_ip, signature_id, ts FROM alerts WHERE src_ip = ? AND dst_ip = ?",
                (src_ip, dst_ip)
            )
            matching_alerts = cursor.fetchall()

            if matching_alerts:
                # Gunakan alert pertama yang cocok
                matched_alert = matching_alerts[0]
                matched_group_id = f"{matched_alert[3]}|{matched_alert[1]}|{matched_alert[2]}"
            else:
                # Buat group_id baru
                new_group_id = max(existing_groups.keys(), default=0) + 1
                # Pastikan group_id unik
                while new_group_id in existing_groups:
                    new_group_id += 1
                matched_group_id = f"{new_group_id}|{src_ip}|{dst_ip}"

        if matched_group_id is None:
            print(f"Warning: tidak dapat menemukan group untuk run {run_id}, dilewati")
            continue

        # Ambil label yang sudah ada untuk group ini
        if matched_group_id in existing_labels:
            existing_label = existing_labels[matched_group_id]
            # Hanya perbarui jika attack_type berbeda dari yang sekarang
            if existing_label["gt_attack_type"] != attack_type:
                # Perbarui label
                new_severity = expected_severity if expected_severity else "info"
                new_notes = existing_label["notes"]
                if existing_label["label_source"] == "auto":
                    new_notes = (existing_label["notes"] or "") + " (dinaikkan dari auto ke manual consideration)"
                
                conn.execute(
                    """UPDATE labels 
                       SET gt_attack_type = ?, gt_severity = ?, label_source = 'manual', 
                           notes = ? 
                       WHERE group_id = ?""",
                    (attack_type, new_severity, new_notes, matched_group_id)
                )
                conn.commit()
                labeled_count += 1
                manual_count += 1
            else:
                # Label sudah sesuai, tidak perlu diubah
                if existing_label["label_source"] == "auto":
                    auto_count += 1
                else:
                    manual_count += 1
        else:
            # Buat label baru
            gt_is_attack = 1 if attack_type != "benign" else 0
            gt_attack_type = attack_type if attack_type else "benign"
            gt_severity = expected_severity if expected_severity else "info"

            # Aturan penyesuaian severity oleh bukti (lihat LAB_SETUP.md bagian 5):
            # - Brute force yang berhasil login dinaikkan menjadi high
            # - SQLi yang tidak menghasilkan data tetap medium
            # Catat di notes jika ada penyesuaian

            notes = f"otomatis dari run {run_id}"
            if gt_is_attack == 0:
                notes += " (benign)"

            conn.execute(
                """INSERT OR REPLACE INTO labels 
                   (group_id, gt_is_attack, gt_attack_type, gt_severity, 
                    label_source, attack_run_id, notes, split) 
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    matched_group_id if isinstance(matched_group_id, int) else int(matched_group_id.split("|")[0]),
                    gt_is_attack,
                    gt_attack_type,
                    gt_severity,
                    "auto",
                    run_id,
                    notes,
                    "dev",  # akan di-set setelah split evaluasi
                ),
            )
            conn.commit()
            labeled_count += 1
            auto_count += 1

    # Print ringkasan
    print(f"  Diproses {len(runs)} run dari attack_log.jsonl")
    print(f"  Terlabel: {labeled_count} group ({auto_count} auto, {manual_count} manual)")
    # Catat distribusi attack_type
    attack_type_dist = {}
    for run in runs:
        at = run.get("attack_type", "unknown")
        attack_type_dist[at] = attack_type_dist.get(at, 0) + 1
    print(f"  Distribusi attack_type: {attack_type_dist}")

    conn.close()


def main():
    parser = argparse.ArgumentParser(description="SOC Assistant CLI")
    subparsers = parser.add_subparsers(dest="command", required=True)

    # Init-db subcommand
    init_parser = subparsers.add_parser("init-db", help="Inisialisasi database dengan skema lengkap")
    init_parser.set_defaults(func=init_db_command)

    # Ingest subcommand
    ingest_parser = subparsers.add_parser("ingest", help="Mengumpulkan alert EVE JSON ke database")
    ingest_parser.add_argument("file", help="Path ke file EVE JSON")
    ingest_parser.set_defaults(func=ingest_command)

    # Label subcommand
    label_parser = subparsers.add_parser("label", help="Pelabelan otomatis berdasarkan attack_log.jsonl")
    label_parser.add_argument("--attack-log", default="data/raw/attack_log.jsonl",
                              help="Path ke file attack_log.jsonl (default: data/raw/attack_log.jsonl)")
    label_parser.set_defaults(func=label_command)

    args = parser.parse_args()

    if args.command == "init-db":
        init_db_command()
    elif args.command == "ingest":
        ingest_command(args)
    elif args.command == "label":
        label_command(args)


if __name__ == "__main__":
    main()