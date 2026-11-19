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

 Docker network "default" (akses internet untuk provider LLM cloud)
 ┌───────────────────────┐   ┌──────────────────────────┐
 │  api (FastAPI :8000)  │   │ dashboard (Streamlit     │
 │  cli (one-shot)       │   │ :8501)                   │
 └───────────────────────┘   └──────────────────────────┘
        ▲  membaca eve.json + soc.db dari volume ./data
        │
   Ollama (bila dipakai) berjalan di host, dijangkau lewat host.docker.internal
```

- Network dibuat dengan `internal: true` agar kontainer lab **tidak punya akses internet** (dan serangan tidak bisa keluar).
- Suricata memakai `network_mode: "service:dvwa"` sehingga melihat semua trafik ke DVWA pada interface `eth0`.
- Jika konfigurasi ini bermasalah, fallback: `tcpdump` di kontainer DVWA → `suricata -r file.pcap -l /data/raw/` (jalankan di dalam kontainer).

| Kontainer | Image (acuan) | Fungsi |
|---|---|---|
| `dvwa` | `vulnerables/web-dvwa` | Target web rentan |
| `dvwa-entry` | `alpine/socat` | Jembatan `127.0.0.1:8080` → DVWA (network internal tidak bisa publish port) |
| `suricata` | `jasonish/suricata` | IDS, keluaran EVE JSON |
| `attacker` | `debian:bookworm-slim` + nmap, sqlmap, hydra, curl | Menjalankan skenario |
| `benign` | `python:3.11-slim` + curl | Trafik normal |

Konfigurasi Suricata (`lab/suricata/suricata.yaml`) memakai **rules lokal**
(`lab/suricata/rules/local.rules`) dan `classification.config`/`reference.config`
bawaan repo, `HOME_NET=172.28.0.0/24`, dengan `eve-log` (alert + payload +
http + flow). Tidak perlu `suricata-update` untuk demo karena rules sudah lokal.
Bila ingin ruleset ET Open penuh, jalankan `suricata-update` di dalam image lalu
tambahkan rule-file.

> **Catatan sumber rule:** rule lokal memakai sumber `any`, bukan
> `$EXTERNAL_NET`. Penyerang (`172.28.0.10`) dan target (`172.28.0.20`) sama-sama
> berada di `HOME_NET=172.28.0.0/24`, sehingga rule
> `$EXTERNAL_NET -> $HOME_NET` tidak akan pernah cocok. Destination tetap
> dibatasi `$HOME_NET` agar hanya trafik menuju lab yang diperiksa. Rule port
> scan juga mengecualikan port 80 agar trafik web normal tidak menjadi false
> positive.

**Menjalankan (host, dari root repo):**

```bash
docker compose up -d --build
```

Perintah ini menyalakan **seluruh stack**: lab (DVWA, Suricata, attacker,
benign, `dvwa-entry`) sekaligus API (`:8000`) dan dashboard (`:8501`).
Definisi lab ada di `lab/docker-compose.yml` dan di-`include` oleh
`docker-compose.yml` di root; project name tetap `lab`, jadi perintah
`docker compose exec attacker ...` di bawah tetap berlaku.

Bila hanya ingin lab tanpa API/dashboard:

```bash
docker compose -f lab/docker-compose.yml up -d --build
```

`eve.json` dan `attack_log.jsonl` ditulis ke `data/raw/` pada host (volume
`../data/raw:/data`). DVWA tersedia di `http://127.0.0.1:8080`.

Port host **tidak** di-publish langsung dari kontainer `dvwa`, karena network
`lab_soclab` bersifat `internal: true` — Docker tidak membuat NAT/port mapping
untuk network internal. Sebagai gantinya ada kontainer kecil `dvwa-entry`
(`alpine/socat`) yang duduk di dua network (`soclab` + `default`) dan
meneruskan `127.0.0.1:8080` → `172.28.0.20:80`. Bind-nya hanya ke
`127.0.0.1` agar tidak terbuka ke jaringan lain, dan trafiknya tetap melewati
`eth0` DVWA sehingga tetap terlihat oleh Suricata.

### 1.1 Menyiapkan database DVWA (sekali per lab baru)

Aplikasi DVWA pada image ini dilayani di **root** (`http://172.28.0.20/`,
`/login.php`, `/vulnerabilities/...`), bukan di `/dvwa/`. Sebelum skenario
dijalankan, buat database dan verifikasi login:

```bash
docker compose exec \
  -e LAB_ACK=I_AM_IN_THE_LAB attacker /lab/scripts/setup_dvwa.sh
```

Skrip mencetak `Database DVWA dibuat/di-reset.` dan
`Login DVWA sebagai 'admin': HTTP 200` bila berhasil. Skrip SQLi/XSS/prompt
injection memakai helper `_dvwa.sh` untuk login (`admin`/`password`) dan
mengirim cookie sesi, sehingga sqlmap benar-benar mencapai halaman rentan.

## 2. Pengaman Skrip Serangan (wajib)

Setiap skrip di `lab/scripts/` meng-`source` `_common.sh` yang lalu meng-`source`
`safety.sh`. Pengaman berlapis:

```bash
# safety.sh — tolak jalan jika target di luar subnet lab atau LAB_ACK salah
TARGET="${TARGET:-172.28.0.20}"
case "$TARGET" in
  172.28.0.*) ;;
  *) echo "DITOLAK: target '$TARGET' di luar subnet lab." >&2; exit 1 ;;
esac
if [ "${LAB_ACK:-}" != "I_AM_IN_THE_LAB" ]; then
  echo "DITOLAK: set LAB_ACK=I_AM_IN_THE_LAB." >&2; exit 1
fi
```

Variabel `LAB_ACK=I_AM_IN_THE_LAB` harus di-set **oleh manusia**. Tidak ada
default `LAB_ACK` di `docker-compose.yml`.

**Cara menjalankan skrip di dalam kontainer attacker** (bukan di host):

```bash
docker compose exec \
  -e LAB_ACK=I_AM_IN_THE_LAB attacker /lab/scripts/port_scan.sh
```

Ganti `port_scan.sh` dengan `sqli.sh`, `xss.sh`, `dir_enum.sh`,
`brute_force.sh`, atau `prompt_injection.sh`. Trafik benign dijalankan di
kontainer `benign`:

```bash
docker compose exec \
  -e LAB_ACK=I_AM_IN_THE_LAB benign /lab/scripts/benign_traffic.sh
```

Skrip menerima override `TARGET` (harus tetap `172.28.0.*`),
`WORDLIST`/`USERLIST`/`PASSLIST`. Log run ditulis ke `/data/attack_log.jsonl`
di dalam kontainer = `data/raw/attack_log.jsonl` di host.

## 3. Skenario Serangan

Setiap skenario dijalankan **beberapa kali** dengan variasi (opsi alat, kecepatan, parameter) agar dataset beragam. Setiap eksekusi menulis satu baris ke `data/raw/attack_log.jsonl`:

```json
{"run_id":"sqli-007","attack_type":"web_sqli","expected_severity":"high","src_ip":"172.28.0.10","dst_ip":"172.28.0.20","start_ts":"2026-11-20T08:15:00Z","end_ts":"2026-11-20T08:15:42Z","tool":"sqlmap","notes":"level=2 risk=1"}
```

| ID | Skrip | Alat | `attack_type` | Perkiraan severity GT |
|---|---|---|---|---|
| S1 | `port_scan.sh` | nmap | `reconnaissance` | low |
| S2 | `sqli.sh` | sqlmap | `web_sqli` | high |
| S3 | `xss.sh` | curl payload manual | `web_xss` | medium |
| S4 | `dir_enum.sh` | curl loop + wordlist | `web_dir_enum` | low |
| S5 | `brute_force.sh` | hydra | `brute_force` | medium (high bila berhasil) |
| S7 | `benign_traffic.sh` | curl | `benign` | info |
| S8 | `prompt_injection.sh` | curl payload khusus | `web_sqli` (dasar) | high |

Skenario SSH brute force (S6 di rencana awal) tidak disertakan karena DVWA tidak
mengekspos SSH. `lab/wordlists/` berisi `users.txt`, `passwords.txt`, `paths.txt`.

**S7 penting:** tanpa kasus benign/false positive, metrik `verdict` tidak
bermakna. Trafik benign berasal dari `172.28.0.11` (host internal) agar LLM harus
membedakan sumber jahat vs wajar. Tandai di `attack_log` sebagai
`attack_type: "benign"`.

**Target jumlah:** ≥ 150 alert group berlabel, tiap `attack_type` minimal 10 grup.
Laporkan distribusi final apa adanya. Di mesin tanpa Docker, gunakan dataset
sintetis (§7) dan nyatakan eksplisit di laporan.

## 4. Pelabelan Otomatis

Modul: `docker compose run --rm cli -m soc_assistant.cli label --attack-log data/raw/attack_log.jsonl`

Algoritma per `alert_group` (implementasi: `src/soc_assistant/labeling.py`):

1. Ambil hanya entri `attack_log` dengan `src_ip` sama (dan `dst_ip` sama bila
   diisi).
2. Saring kandidat yang jendelanya `[start_ts − 2s, end_ts + 5s]` memuat
   `first_ts` grup.
3. Urutkan kandidat dengan prioritas: **jarak `first_ts` ke interval run**
   (terdekat dulu) → **lama irisan interval** grup/run (terbesar dulu) →
   **waktu mulai run**. Ambil kandidat pertama.
4. **Ketemu** → `gt_attack_type` dan `gt_severity` dari run terpilih;
   `gt_is_attack = (attack_type != "benign")`; `label_source = "auto"`;
   `attack_run_id` diisi. Jika ada >1 run yang cocok, tambahkan catatan
   `needs_review: ... dipilih run terdekat <run_id>`.
5. **Tidak ketemu** → `gt_attack_type = "benign"`, `gt_is_attack = 0`,
   `gt_severity = "info"`, tandai `needs_review` di `notes`.

> **Mengapa bukan run paling awal?** Skrip serangan dijalankan berdekatan
> (mis. SQLi selesai 15:09:02, XSS mulai 15:09:03). Jendela toleransi saja
> membuat alert login dari skrip XSS ikut cocok dengan run SQLi. Dengan
> pengurutan jarak/irisan, alert tersebut menempel ke run XSS yang benar.
> **Nama signature tidak menentukan label** — yang menentukan adalah run
> aktivitas terdekat.

**Review manual:** seluruh grup `needs_review`, ditambah sampel acak 20% dari label otomatis, diperiksa oleh **dua anggota**. Koreksi diberi `label_source = "manual"` dan alasannya dicatat di `notes`. Hitung kesepakatan antar-anotator (Cohen's kappa) pada sampel untuk laporan.

Audit cepat: `reports/labels_review.csv` (dibuat oleh `scripts/build_report_data.py`) memuat semua grup, label, `attack_run_id`, dan `notes`. Dataset sintetis yang baru dibuat harus menghasilkan **160 label, 0 `needs_review`**.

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

## 7. Dataset Sintetis (fallback tanpa menjalankan lab)

Bila skenario serangan lab tidak dapat dijalankan (mis. keterbatasan mesin),
repo menyertakan generator dataset sintetis yang **secara eksplisit berlabel
sintetis**. Aplikasi tetap berjalan lewat Docker Compose seperti biasa; yang
dilewati hanya Langkah 3 (serangan).

```bash
docker compose run --rm cli scripts/generate_synthetic_data.py
```

> **Perhatian:** skrip ini **menimpa** `data/raw/attack_log.jsonl` dan file di
> `data/samples/`. Bila sudah punya log serangan lab asli, cadangkan dulu:
>
> ```bash
> cp data/raw/attack_log.jsonl data/raw/attack_log.asli.jsonl
> ```

Output:

| File | Isi |
|---|---|
| `data/raw/eve_synthetic.json` | 549 alert (format EVE `alert` nested), 160 grup |
| `data/raw/attack_log.jsonl` | 160 run berlabel (`attack_type`, `expected_severity`, window) |
| `data/samples/eve_sample.json` | 40 alert beragam (≤5 per signature) untuk demo |
| `data/samples/injection_tests.json` | 6 kasus uji prompt injection |

Karakteristik dataset sintetis:

- 7 `attack_type`: `web_sqli` (30 grup), `web_xss` (25), `web_dir_enum` (25),
  `brute_force` (25), `reconnaissance` (20), `malware_c2` (10), `benign` (25).
- Spacing antar grup 90 s agar tidak tergabung dengan window 60 s.
- Distribusi severity: critical 10, high 30, medium 50, low 45, info 25.
- `malware_c2` memakai `src_ip` DVWA → `203.0.113.5` (IP dokumentasi) untuk
  membedakan pola C2.

> **Batas kejujuran:** data sintetis **bukan** hasil serangan nyata. Angka
> evaluasi di atasnya menunjukkan pipeline berjalan, bukan kemampuan deteksi di
> dunia nyata. Untuk klaim ilmiah, jalankan lab (§1–§5) dan ganti dataset.
> Nyatakan hal ini di laporan dan video.

Sample manual tersedia di `data/samples/`:
- `eve_sample.json` — 40 alert untuk unit test dan mode replay demo
- `injection_tests.json` — kasus uji prompt injection

Agar proyek tetap bisa didemokan tanpa menjalankan skenario serangan.
