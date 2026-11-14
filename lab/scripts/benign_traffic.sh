#!/usr/bin/env bash
# benign_traffic.sh — Skenario S7: trafik benign untuk mengukur false positive.
# attack_type: benign | expected_severity: info | alat: curl
# Jalankan di kontainer benign:
#   docker compose -f lab/docker-compose.yml exec \
#     -e LAB_ACK=I_AM_IN_THE_LAB benign /lab/scripts/benign_traffic.sh

set -euo pipefail
# shellcheck source=/dev/null
source "$(dirname "$0")/_common.sh"

UA="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
echo "[S7] Trafik benign ke http://$TARGET/dvwa/"
for _ in 1 2 3 4 5 6 7 8 9 10; do
  curl -s -A "$UA" "http://$TARGET/dvwa/" >/dev/null 2>&1 || true
  curl -s -A "$UA" "http://$TARGET/dvwa/login.php" >/dev/null 2>&1 || true
done

log_run "benign-$(date +%s)" "benign" "info" "curl" \
  "Trafik HTTP normal ke halaman DVWA"
