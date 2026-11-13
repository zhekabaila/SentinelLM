#!/bin/bash
# safety.sh — tolak jalan jika target di luar subnet lab
# Harus disource sebelum menjalankan skrip seranganapun

# Default target adalah DVWA container
TARGET="${TARGET:-172.28.0.20}"

# Cek apakah target dalam subnet lab 172.28.0.0/24
case "$TARGET" in
  172.28.0.*)
    # Subnet lab terverifikasi, lanjutkan
    ;;
  *)
    echo "DITOLAK: target di luar subnet lab ($TARGET). Set LAB_ACK=I_AM_IN_THE_LAB jika benar-benar ingin menjalankan di target luar lab (TIDAN DILARANG)."
    exit 1
    ;;
esac

# Pastikan variabel LAB_ACK telah diset oleh manusia
# Ini adalah lapisan keamanan kedua: skrip tidak akan berjalan tanpa variabel ini
if [ -z "$LAB_ACK" ] || [ "$LAB_ACK" != "I_AM_IN_THE_LAB" ]; then
    echo "DITOLAK: variabel lingkungan LAB_ACK tidak diset atau salah."
    echo "Set LAB_ACK=I_AM_IN_THE_LAB sebelum menjalankan skrip serangan."
    echo "Alasan: Mengamankan agar skrip serangan hanya berjalan di lingkungan lab yang disengaja."
    exit 1
fi

# Jika kita sampai di sini, pengamanan terpenuhi
echo "Pengamanan terverifikasi: target $TARGET dalam subnet lab, LAB_ACK terverifikasi."