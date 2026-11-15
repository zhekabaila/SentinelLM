#!/usr/bin/env bash
# setup_dvwa.sh — S0: siapkan database dan verifikasi login DVWA.
# Jalankan sekali setelah kontainer lab menyala, SEBELUM skenario serangan:
#   docker compose -f lab/docker-compose.yml exec \
#     -e LAB_ACK=I_AM_IN_THE_LAB attacker /lab/scripts/setup_dvwa.sh
#
# Skrip ini membuat/mengulang database DVWA dan memastikan kredensial
# admin/password bisa dipakai oleh skrip SQLi dan XSS.

set -euo pipefail
# shellcheck source=/dev/null
source "$(dirname "$0")/_common.sh"
# shellcheck source=/dev/null
source "$(dirname "$0")/_dvwa.sh"

JAR=/tmp/dvwa_setup_cookies.txt
rm -f "$JAR"

echo "[S0] Menyiapkan database DVWA di http://$TARGET/"
curl -s -c "$JAR" -o /dev/null "http://$TARGET/login.php" || true

TOKEN=$(curl -s -b "$JAR" -c "$JAR" "http://$TARGET/setup.php" \
  | grep -o "name='user_token' value='[a-f0-9]*'" \
  | sed "s/.*value='//;s/'$//")

if [ -n "$TOKEN" ]; then
  curl -s -b "$JAR" -c "$JAR" -o /dev/null \
    -d "create_db=Create / Reset Database&user_token=$TOKEN" \
    "http://$TARGET/setup.php" || true
  echo "Database DVWA dibuat/di-reset."
else
  echo "PERINGATAN: form setup DVWA tidak ditemukan; lewati reset database." >&2
fi

dvwa_login
CODE=$(curl -s -b "$DVWA_COOKIE" -o /dev/null -w "%{http_code}" "http://$TARGET/index.php")
echo "Login DVWA sebagai '$DVWA_USER': HTTP $CODE"
if [ "$CODE" != "200" ]; then
  echo "PERINGATAN: login DVWA gagal (HTTP $CODE)." >&2
fi
