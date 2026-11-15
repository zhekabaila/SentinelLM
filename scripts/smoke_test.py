#!/usr/bin/env python3
"""Smoke test: triase satu alert contoh ke Ollama dan cetak hasil + latensi.

Tidak menyentuh database produksi. Jalankan dari root repo:
    python scripts/smoke_test.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
for path in (PROJECT_ROOT, SRC_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from soc_assistant.config import settings  # noqa: E402
from soc_assistant.enrich import build_triage_context  # noqa: E402
from soc_assistant.ingest import read_eve_events  # noqa: E402
from soc_assistant.normalize import normalize_alert  # noqa: E402
from soc_assistant.triage.engine import TriageEngine  # noqa: E402


def main() -> int:
    sample_path = PROJECT_ROOT / "data" / "samples" / "eve_sample.json"
    if not sample_path.exists():
        print(f"Sample tidak ditemukan: {sample_path}")
        return 1

    events = read_eve_events(sample_path)
    normalized = [item for item in (normalize_alert(event) for event in events) if item]
    if not normalized:
        print("Tidak ada alert valid pada sample.")
        return 1

    alert = normalized[0]
    context = build_triage_context(
        [alert],
        enrichment="on",
        first_ts=alert["ts"],
        last_ts=alert["ts"],
        related_signatures=[],
    )

    engine = TriageEngine()
    print(
        f"Provider: {settings.llm_provider()} | model: {settings.default_model()} "
        f"| prompt: {settings.PROMPT_VERSION}"
    )
    print(f"Alert: {alert['signature']} dari {alert['src_ip']} ke {alert['dst_ip']}")
    result = engine.execute(context)

    print(f"valid_json : {result.get('valid_json')}")
    print(f"attempts   : {result.get('attempts')}")
    print(f"latency_ms : {result.get('latency_ms')}")
    if result.get("valid_json"):
        print(
            json.dumps(
                {
                    "verdict": result.get("verdict"),
                    "severity": result.get("severity"),
                    "attack_category": result.get("attack_category"),
                    "confidence": result.get("confidence"),
                    "summary": result.get("summary"),
                },
                indent=2,
                ensure_ascii=False,
            )
        )
        return 0

    print("Respons mentah:")
    print(result.get("raw_response"))
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
