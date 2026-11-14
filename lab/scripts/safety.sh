#!/usr/bin/env bash
# safety.sh — pengaman wajib untuk semua skrip lab.
# Menolak target di luar subnet lab 172.28.0.0/24 dan menuntut LAB_ACK.
# File ini disource oleh _common.sh.

set -euo pipefail

TARGET="${TARGET:-172.28.0.20}"

case "$TARGET" in
  172.28.0.*)
    ;;
  *)
    echo "DITOLAK: target '$TARGET' di luar subnet lab 172.28.0.0/24." >&2
    echo "Skrip ini hanya boleh menyasar kontainer lab lokal." >&2
    exit 1
    ;;
esac

if [ "${LAB_ACK:-}" != "I_AM_IN_THE_LAB" ]; then
    echo "DITOLAK: set LAB_ACK=I_AM_IN_THE_LAB untuk mengonfirmasi lingkungan lab." >&2
    exit 1
fi

echo "Pengamanan terverifikasi: target $TARGET di subnet lab, LAB_ACK valid."
