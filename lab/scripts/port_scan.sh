#!/usr/bin/env bash
# port_scan.sh — Skenario S1: port scan.
# attack_type: reconnaissance | expected_severity: low | alat: nmap
# Jalankan di kontainer attacker:
#   docker compose -f lab/docker-compose.yml exec \
#     -e LAB_ACK=I_AM_IN_THE_LAB attacker /lab/scripts/port_scan.sh

set -euo pipefail
# shellcheck source=/dev/null
source "$(dirname "$0")/_common.sh"

echo "[S1] Port scan ke $TARGET"
nmap -sT -Pn -T4 -p 80,3306,8080 "$TARGET" || true

log_run "recon-$(date +%s)" "reconnaissance" "low" "nmap" \
  "Port scan nmap pada port 80,3306,8080"
