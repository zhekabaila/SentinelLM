"""CLI SOC Assistant: init-db, ingest, group, label, split, triage, status."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Optional

from soc_assistant.config import settings
from soc_assistant.db import repo
from soc_assistant.db.schema import get_connection, init_db
from soc_assistant.grouping import persist_groups
from soc_assistant.ingest import ingest_file
from soc_assistant.labeling import assign_splits, label_groups
from soc_assistant.triage.service import triage_batch


def _connect(args):
    init_db(getattr(args, "db", None))
    return get_connection(getattr(args, "db", None))


def cmd_init_db(args) -> int:
    ok = init_db(args.db)
    print(f"Database siap: {settings.resolved_db_path() if not args.db else args.db}")
    return 0 if ok else 1


def cmd_ingest(args) -> int:
    init_db(args.db)
    stats = ingest_file(args.file, args.db, auto_init=False)
    print(
        f"Di-ingest: {stats['ingested']} baru, {stats['duplicates']} duplikat, "
        f"{stats['skipped']} bukan alert, {stats['invalid']} invalid"
    )
    return 0


def cmd_group(args) -> int:
    conn = _connect(args)
    try:
        count = persist_groups(conn, args.window)
        print(f"Grouping selesai: {count} grup (window {args.window or settings.GROUP_WINDOW_SECONDS}s)")
        return 0
    finally:
        conn.close()


def cmd_label(args) -> int:
    conn = _connect(args)
    try:
        stats = label_groups(conn, args.attack_log)
        print(json.dumps(stats, indent=2, ensure_ascii=False))
        if not args.no_split:
            split_stats = assign_splits(conn, force=args.force_split)
            print(json.dumps(split_stats, indent=2, ensure_ascii=False))
        return 0
    finally:
        conn.close()


def cmd_split(args) -> int:
    conn = _connect(args)
    try:
        stats = assign_splits(
            conn, dev_ratio=args.dev_ratio, seed=args.seed, force=args.force
        )
        print(json.dumps(stats, indent=2, ensure_ascii=False))
        return 0
    finally:
        conn.close()


def cmd_triage(args) -> int:
    conn = _connect(args)
    try:
        result = triage_batch(
            conn,
            model=args.model or settings.default_model(args.provider),
            prompt_version=args.prompt_version,
            enrichment=args.enrichment,
            split=None if args.split == "all" else args.split,
            limit=args.limit,
            force=args.force,
            provider=args.provider,
        )
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0
    finally:
        conn.close()


def cmd_status(args) -> int:
    conn = _connect(args)
    try:
        print(json.dumps(repo.stats(conn), indent=2, ensure_ascii=False))
        return 0
    finally:
        conn.close()


def cmd_pipeline(args) -> int:
    """init-db -> ingest -> group -> label -> split dalam satu perintah."""
    init_db(args.db)
    stats = ingest_file(args.eve, args.db, auto_init=False)
    conn = get_connection(args.db)
    try:
        group_count = persist_groups(conn, args.window)
        label_stats = label_groups(conn, args.attack_log)
        split_stats = assign_splits(
            conn, dev_ratio=args.dev_ratio, seed=args.seed, force=args.force_split
        )
        summary = {
            "ingest": stats,
            "groups": group_count,
            "labels": label_stats,
            "split": split_stats,
        }
        print(json.dumps(summary, indent=2, ensure_ascii=False))
        return 0
    finally:
        conn.close()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="SOC Assistant CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("init-db", help="Inisialisasi database")
    p.add_argument("--db", default=None)
    p.set_defaults(func=cmd_init_db)

    p = sub.add_parser("ingest", help="Ingest file EVE JSON/JSONL")
    p.add_argument("file")
    p.add_argument("--db", default=None)
    p.set_defaults(func=cmd_ingest)

    p = sub.add_parser("group", help="Hitung grup alert dan simpan ke DB")
    p.add_argument("--window", type=int, default=None)
    p.add_argument("--db", default=None)
    p.set_defaults(func=cmd_group)

    p = sub.add_parser("label", help="Label otomatis dari attack_log.jsonl")
    p.add_argument("--attack-log", default="data/raw/attack_log.jsonl")
    p.add_argument("--no-split", action="store_true", help="Jangan bagi split")
    p.add_argument("--force-split", action="store_true", help="Paksa bagi ulang split")
    p.add_argument("--db", default=None)
    p.set_defaults(func=cmd_label)

    p = sub.add_parser("split", help="Bagi split dev/test (stratified, seed tetap)")
    p.add_argument("--dev-ratio", type=float, default=None)
    p.add_argument("--seed", type=int, default=None)
    p.add_argument("--force", action="store_true", help="Paksa bagi ulang walau sudah beku")
    p.add_argument("--db", default=None)
    p.set_defaults(func=cmd_split)

    p = sub.add_parser("triage", help="Triase grup dengan provider LLM aktif")
    p.add_argument("--split", choices=["dev", "test", "all"], default="all")
    p.add_argument(
        "--provider",
        default=settings.LLM_PROVIDER,
        help="ollama (lokal) atau openai_compat (cloud)",
    )
    p.add_argument("--model", default=None)
    p.add_argument("--prompt-version", default=settings.PROMPT_VERSION)
    p.add_argument("--enrichment", choices=["on", "off"], default=settings.ENRICHMENT)
    p.add_argument("--limit", type=int, default=None)
    p.add_argument("--force", action="store_true")
    p.add_argument("--db", default=None)
    p.set_defaults(func=cmd_triage)

    p = sub.add_parser("status", help="Ringkasan isi database")
    p.add_argument("--db", default=None)
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("pipeline", help="ingest -> group -> label -> split")
    p.add_argument("--eve", required=True)
    p.add_argument("--attack-log", default="data/raw/attack_log.jsonl")
    p.add_argument("--window", type=int, default=None)
    p.add_argument("--dev-ratio", type=float, default=None)
    p.add_argument("--seed", type=int, default=None)
    p.add_argument("--force-split", action="store_true")
    p.add_argument("--db", default=None)
    p.set_defaults(func=cmd_pipeline)

    return parser


def main(argv: Optional[list[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
