#!/bin/bash
# port_scan.sh — Skenario S1: Port scan
# attack_type: reconnaissance
# expected_severity: low
# Ulangi: 6×
# Alat: nmap
# Jalankan: LAB_ACK=I_AM_IN_THE_LAB ./lab/scripts/port_scan.sh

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
TOOL="${TOOL:-nmap}"

# Record start time
START_TS=$(date -u +"%Y-%m-%dT%H:%M:%SZ")

# Jalankan nmap scan
# -sS: SYN scan (stealth), -Pn: treat all hosts as online, -T4: faster timing
# -oA: output in all formats, -p-: scan all ports
# Focus on common services port for DVWA
nmap -sS -Pn -T4 -oA "port_scan_$TOOL" -p 80,3306,33060 "$TARGET" 2>&1 || true

# Record end time
END_TS=$(date -u +"%Y-%m-%dT%H:%M:%SZ")

# Extract duration (rough estimate in seconds)
DURATION_SECONDS=30

# Tulis ke attack_log.jsonl
RUN_ID="recon-$(date +%s)"
cat >> data/raw/attack_log.jsonl <<EOF
{"run_id":"$RUN_ID","attack_type":"reconnaissance","expected_severity":"low","src_ip":"172.28.0.10","dst_ip":"$TARGET","start_ts":"$START_TS","end_ts":"$END_TS","tool":"$TOOL","notes":"Port scan nmap standar, common ports"}
EOF

echo "Port scan selesai. Run ID: $RUN_ID"