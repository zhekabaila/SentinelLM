#!/usr/bin/env bash
# dir_enum.sh — Skenario S4: directory enumeration.
# attack_type: web_dir_enum | expected_severity: low | alat: curl
# Jalankan di kontainer attacker:
#   docker compose -f lab/docker-compose.yml exec \
#     -e LAB_ACK=I_AM_IN_THE_LAB attacker /lab/scripts/dir_enum.sh

set -euo pipefail
# shellcheck source=/dev/null
source "$(dirname "$0")/_common.sh"

WORDLIST="${WORDLIST:-/lab/wordlists/paths.txt}"
if [ ! -r "$WORDLIST" ]; then
  WORDLIST="$SCRIPT_DIR/../wordlists/paths.txt"
fi

# DVWA pada image ini dilayani di root web (bukan /dvwa/).
echo "[S4] Directory enumeration ke http://$TARGET/ ($WORDLIST)"
while IFS= read -r path; do
  [ -z "$path" ] && continue
  curl -s -o /dev/null -w "%{http_code} %{url_effective}\n" \
    "http://$TARGET/$path" 2>/dev/null || true
done < "$WORDLIST"

log_run "direnum-$(date +%s)" "web_dir_enum" "low" "curl" \
  "Directory enumeration dengan daftar path lokal"
