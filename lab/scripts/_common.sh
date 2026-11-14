#!/usr/bin/env bash
# _common.sh — helper bersama skrip lab (sumber: safety, path log, timestamp).
# Jangan dijalankan langsung.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGET="${TARGET:-172.28.0.20}"

# Di dalam kontainer hasil compose, data di-mount ke /data.
# Di host, fallback ke data/raw milik repo.
if [ -n "${DATA_DIR:-}" ]; then
  :
elif [ -d /data ] && [ -w /data ]; then
  DATA_DIR=/data
else
  DATA_DIR="$SCRIPT_DIR/../../data/raw"
fi
mkdir -p "$DATA_DIR"

START_TS="$(date -u +"%Y-%m-%dT%H:%M:%SZ")"
SRC_IP="${SRC_IP:-$(hostname -i 2>/dev/null | awk '{print $1}')}"
SRC_IP="${SRC_IP:-172.28.0.10}"

# log_run <run_id> <attack_type> <expected_severity> <tool> <notes>
log_run() {
  local run_id="$1" attack_type="$2" severity="$3" tool="$4" notes="$5"
  local end_ts
  end_ts="$(date -u +"%Y-%m-%dT%H:%M:%SZ")"
  printf '{"run_id":"%s","attack_type":"%s","expected_severity":"%s","src_ip":"%s","dst_ip":"%s","start_ts":"%s","end_ts":"%s","tool":"%s","notes":"%s"}\n' \
    "$run_id" "$attack_type" "$severity" "$SRC_IP" "$TARGET" \
    "$START_TS" "$end_ts" "$tool" "$notes" \
    >> "$DATA_DIR/attack_log.jsonl"
  echo "Tercatat: $run_id -> $DATA_DIR/attack_log.jsonl"
}

# shellcheck source=/dev/null
source "$SCRIPT_DIR/safety.sh"
