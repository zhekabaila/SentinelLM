# LAB_SETUP.md — Lab, Skenario Serangan, dan Pelabelan

> **Peringatan etika:** semua aktivitas di dokumen ini hanya boleh menyasar kontainer lab lokal. Lihat `AGENTS.md` bagian 5.

## 1. Topologi Lab

```
                 Docker network "soclab" (172.28.0.0/24, internal)
 ┌───────────────┐         ┌───────────────────────────────┐
 │  attacker     │ ──────▶ │  dvwa  (172.28.0.20)          │
 │ 172.28.0.10   │         │   └─ suricata (berbagi netns) │──▶ eve.json (volume)
 │ nmap/sqlmap/  │         └───────────────────────────────┘
 │ hydra/curl    │
 ├───────────────┤
 │  benign       │ ──────▶ dvwa (trafik normal)
 │ 172.28.0.11   │
 └───────────────┘
 Host: Ollama + FastAPI + Streamlit (di luar Docker, membaca eve.json dari volume)
```

- Network dibuat dengan `internal: true` agar kontainer lab **tidak punya akses internet** (dan serangan tidak bisa keluar).
- Suricata memakai `network_mode: "service:dvwa"` sehingga melihat semua trafik ke DVWA pada interface `eth0`.
- Jika konfigurasi ini bermasalah, fallback: `tcpdump` di kontainer DVWA → `suricata -r file.pcap -l data/raw/`.

| Kontainer | Image (acuan) | Fungsi |
|---|---|---|
| `dvwa` | `vulnerables/web-dvwa` | Target web rentan |
| `suricata` | `jasonish/suricata` | IDS, ruleset ET Open, keluaran EVE JSON |
| `attacker` | image Debian/Kali ringan + nmap, sqlmap, hydra, curl | Menjalankan skenario |
| `benign` | image Python/curl | Trafik normal |

> Agent: verifikasi tag image dan opsi konfigurasi saat membuat `docker-compose.yml`. Jika ragu, tanyakan.

Konfigurasi Suricata (`lab/suricata/suricata.yaml`): aktifkan `eve-log` dengan tipe `alert` (dengan `payload-printable`, `http`) dan `http`; set `HOME_NET` ke `172.28.0.0/24`. Jalankan `suricata-update` (ET Open) sebelum dipakai.

## 2. Pengaman Skrip Serangan (wajib)

Setiap skrip di `lab/scripts/` diawali dengan `source safety.sh`:

```bash
# safety.sh — tolak jalan jika target di luar subnet lab
TARGET="${TARGET:-172.28.0.20}"
case "$TARGET" in
  172.28.0.*) ;;
  *) echo "DITOLAK: target di luar subnet lab ($TARGET)"; exit 1 ;;
esac
```

Skrip juga hanya boleh berjalan jika variabel `LAB_ACK=I_AM_IN_THE_LAB` di-set oleh manusia.

## 3. Skenario Serangan

Setiap skenario dijalankan **beberapa kali** dengan variasi (opsi alat, kecepatan, parameter) agar dataset beragam. Setiap eksekusi menulis satu baris ke `data/raw/attack_log.jsonl`:

```json
{"run_id":"sqli-007","attack_type":"web_sqli","expected_severity":"high","src_ip":"172.28.0.10","dst_ip":"172.28.0.20","start_ts":"2026-11-20T08:15:00Z","end_ts":"2026-11-20T08:15:42Z","tool":"sqlmap","notes":"level=2 risk=1"}
```

| ID | Skenario | Alat | `attack_type` | Perkiraan severity GT | Ulangi |
|---|---|---|---|---|---|
| S1 | Port scan (SYN, connect, agresif) | nmap | `reconnaissance` | low | 6× |
| S2 | SQL injection pada DVWA | sqlmap, curl manual | `web_sqli` | high | 8× |
| S3 | XSS reflected/stored | curl payload manual | `web_xss` | medium | 6× |
| S4 | Directory enumeration | gobuster/dirb atau curl loop | `web_dir_enum` | low | 5× |
| S5 | Brute force login DVWA | hydra | `brute_force` | medium (high bila berhasil) | 6× |
| S6 | Brute force SSH (opsional, bila SSH di target) | hydra | `brute_force` | medium | 3× |
| S7 | Trafik benign + pemicu false positive | curl, scanner internal terjadwal, user-agent aneh sah | `benign` | info/low | 10× |
| S8 | Injeksi prompt di payload (uji ketahanan) | curl dengan payload khusus | sesuai serangan dasarnya | sama dengan serangan dasar | 5× |

**S7 penting:** tanpa kasus benign/false positive, metrik `verdict` tidak bermakna. Contoh: memindai target lab dari `benign` sebagai "vulnerability scan terjadwal" yang sah, atau HTTP request normal ber-user-agent mirip alat otomatis. Tandai di `attack_log` dengan `attack_type: "benign"`.

**Target jumlah:** ≥ 150 alert group berlabel, dengan tiap `attack_type` minimal 10 group. Laporkan distribusi final apa adanya.

## 4. Pelabelan Otomatis

Modul: `python -m soc_assistant.cli label --attack-log data/raw/attack_log.jsonl`

Algoritma per `alert_group`:
1. Cari entri `attack_log` dengan `src_ip` sama dan `[start_ts − 2s, end_ts + 5s]` yang memuat `first_ts` grup.
2. **Ketemu** → `gt_attack_type` dan `gt_severity` dari entri; `gt_is_attack = (attack_type != "benign")`; `label_source = "auto"`; `attack_run_id` diisi.
3. **Tidak ketemu** → `gt_attack_type = "benign"`, `gt_is_attack = 0`, `gt_severity = "info"`, tandai `needs_review` di `notes`.
4. Satu grup menimpa dua run → tandai `needs_review`.

**Review manual:** seluruh grup `needs_review`, ditambah sampel acak 20% dari label otomatis, diperiksa oleh **dua anggota**. Koreksi diberi `label_source = "manual"` dan alasannya dicatat di `notes`. Hitung kesepakatan antar-anotator (Cohen's kappa) pada sampel untuk laporan.

**Penyesuaian severity oleh bukti:** brute force yang akhirnya berhasil login (status 302 ke halaman dalam, atau log DVWA) dinaikkan menjadi `high`. SQLi yang tidak menghasilkan data (status error) tetap `medium`. Catat alasannya di `notes`.

## 5. Rubrik Severity Ground Truth

(Harus identik dengan rubrik pada system prompt `LLM_SPEC.md`.)

| Severity | Kriteria |
|---|---|
| `info` | Trafik normal atau alert tanpa risiko (false positive) |
| `low` | Pengintaian/pemindaian tanpa tanda eksploitasi |
| `medium` | Percobaan serangan tanpa tanda keberhasilan, atau brute force kecil |
| `high` | Percobaan eksploitasi jelas pada aset penting, atau ada tanda keberhasilan |
| `critical` | Eksploitasi berhasil pada aset kritikal, C2 aktif, eksfiltrasi |

> Dengan lab DVWA saja, kelas `critical` kemungkinan sangat sedikit atau nol. Jika begitu, nyatakan di laporan dan gunakan metrik biner (eskalasi = high/critical) sebagai metrik utama.

## 6. Inventory Aset — `config/assets.yaml`

```yaml
assets:
  172.28.0.20: {role: "web-server (DVWA)", criticality: "high"}
  172.28.0.10: {role: "workstation tidak dikenal (attacker lab)", criticality: "low"}
  172.28.0.11: {role: "workstation pengguna internal", criticality: "low"}
```

> Catatan integritas: peran `attacker` pada `172.28.0.10` **tidak boleh** dimasukkan ke prompt sebagai "attacker" karena membocorkan jawaban. Gunakan deskripsi netral seperti "host eksternal tidak dikenal" dan jaga agar peran `benign` tidak terlalu jelas "baik" (mis. "host internal"). Periksa ini pada evaluasi ablasi.

## 7. Sample Data Cadangan

Simpan hasil run yang bagus di `data/samples/`:
- `eve_sample.json` (±50 alert, untuk unit test dan mode replay demo)
- `eve_labeled_sample.json` + `labels_sample.csv`
- `injection_tests.json` (alert uji prompt injection)

Agar proyek tetap bisa didemokan tanpa Docker menyala.
