#!/bin/bash
# benign_traffic.sh — Skenario S7: Trafik benign + false positive
# attack_type: benign
# expected_severity: info/low
# Ulangi: 10×
# Alat: curl, scanner internal terjadwal, user-agent aneh sah
# Jalankan: LAB_ACK=I_AM_IN_THE_LAB ./lab/scripts/benign_traffic.sh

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

# Trafik benign: HTTP request normal ke DVWA (tidak ada exploit)
# Request halaman utama DVWA dengan user-agent browser normal
BENIGN_OUTPUT=$(curl -s "http://$TARGET/dvwa/" -H "User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36" 2>&1 || true)

# Record end time
END_TS=$(date -u +"%Y-%m-%dT%H:%M:%SZ")

# Duration estimate
DURATION_SECONDS=5

# Tulis ke attack_log.jsonl — S7 PENTING: tandai sebagai benign
RUN_ID="benign-$(date +%s)"
cat >> data/raw/attack_log.jsonl <<EOF
{"run_id":"$RUN_ID","attack_type":"benign","expected_severity":"info","src_ip":"172.28.0.11","dst_ip":"$TARGET","start_ts":"$START_TS","end_ts":"$END_TS","tool":"curl","notes":"Trafik HTTP normal ke DVWA, user-agent browser. PENTING: Kasus ini membuat dataset memiliki false positive/benign untuk evaluasi verdict."}
EOF

echo "Benign traffic selesai. Run ID: $RUN_ID"