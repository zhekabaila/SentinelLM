#!/bin/bash
# dir_enum.sh — Skenario S4: Directory enumeration
# attack_type: web_dir_enum
# expected_severity: low
# Ulangi: 5×
# Alat: gobuster/dirb atau curl loop
# Jalankan: LAB_ACK=I_AM_IN_THE_LAB ./lab/scripts/dir_enum.sh

set -euo pipefail

# Safety check - require LAB_ACK
if [ -z "$LAB_ACK" ] || [ "$LAB_ACK" != "I_AM_IN_THE_LAB" ]; then
    echo "DITOLAK: Set LAB_ACK=I_AM_IN_THE_LAB sebelum menjalankan skrip ini."
    exit 1
fi

# Source safety check
source "$(dirname "$0")/safety.sh"

# Target dan alat bisa di-override via env, tapi harus dalam subnet lab
TARGET="${TARGET:-172.28.0.20}"

# Record start time
START_TS=$(date -u +"%Y-%m-%dT%H:%M:%SZ")

# Jalankan directory enumeration dengan curl loop (alternatif gobuster)
# Dictionary direktori sederhana untuk DVWA
DICT="/usr/share/wordlists/dirb/common.txt 2>/dev/null || echo 'dirb-common-not-found'"
DICT_PATH=$(eval echo "$DICT")

# Coba gunakan gobuster jika tersedia, kurup curl loop jika tidak
if command -v gobuster &>/dev/null && [ "$DICT_PATH" != "dirb-common-not-found" ]; then
    gobuster dir -u "http://$TARGET/dvwa/" -w "$DICT_PATH" -x php,html,txt 2>&1 | head -50 > /dev/null || true
else
    # Fallback: curl loop dengan daftar directory sederhana
    COMMON_DIRS=("index.php" "login.php" "logout.php" "config.php" "db.php" "upload.php")
    for DIR in "${COMMON_DIRS[@]}"; do
        curl -s -o /dev/null -w "%{http_code} %{url_effective}\n" "http://$TARGET/dvwa/$DIR" 2>&1 || true
    done > /dev/null
fi

# Record end time
END_TS=$(date -u +"%Y-%m-%dT%H:%M:%SZ")

# Duration estimate
DURATION_SECONDS=15

# Tulis ke attack_log.jsonl
RUN_ID="direnum-$(date +%s)"
cat >> data/raw/attack_log.jsonl <<EOF
{"run_id":"$RUN_ID","attack_type":"web_dir_enum","expected_severity":"low","src_ip":"172.28.0.10","dst_ip":"$TARGET","start_ts":"$START_TS","end_ts":"$END_TS","tool":"gobuster/curl","notes":"Directory enumeration ke DVWA"}
EOF

echo "Directory enumeration selesai. Run ID: $RUN_ID"