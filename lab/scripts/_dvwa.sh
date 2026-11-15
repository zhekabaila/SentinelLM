#!/usr/bin/env bash
# _dvwa.sh — helper login DVWA untuk skrip skenario.
# Bukan untuk dijalankan langsung; di-source setelah _common.sh.
# Menyimpan cookie sesi di /tmp dan mengekspor DVWA_COOKIE
# (PHPSESSID + security=low) agar sqlmap/curl memakai sesi terautentikasi.
#
# Prasyarat: database DVWA sudah dibuat lewat lab/scripts/setup_dvwa.sh.

set -euo pipefail

DVWA_COOKIE_JAR="${DVWA_COOKIE_JAR:-/tmp/dvwa_cookies.txt}"
DVWA_USER="${DVWA_USER:-admin}"
DVWA_PASS="${DVWA_PASS:-password}"

# dvwa_login -> mengisi variabel global DVWA_COOKIE.
dvwa_login() {
  rm -f "$DVWA_COOKIE_JAR"

  local token
  token=$(curl -s -c "$DVWA_COOKIE_JAR" "http://$TARGET/login.php" \
    | grep -o "name='user_token' value='[a-f0-9]*'" \
    | sed "s/.*value='//;s/'$//")

  if [ -z "$token" ]; then
    echo "PERINGATAN: token login DVWA tidak ditemukan." >&2
    echo "Jalankan dulu: setup_dvwa.sh" >&2
    DVWA_COOKIE="security=low"
    export DVWA_COOKIE
    return 0
  fi

  curl -s -b "$DVWA_COOKIE_JAR" -c "$DVWA_COOKIE_JAR" -o /dev/null \
    -d "username=$DVWA_USER&password=$DVWA_PASS&Login=Login&user_token=$token" \
    "http://$TARGET/login.php" || true

  local sid
  sid=$(awk '$6 == "PHPSESSID" {print $7}' "$DVWA_COOKIE_JAR" | tail -1)
  if [ -n "$sid" ]; then
    DVWA_COOKIE="PHPSESSID=$sid; security=low"
  else
    DVWA_COOKIE="security=low"
  fi
  export DVWA_COOKIE
}
