# 09 — Lab Serangan dan Dataset

Lab adalah sumber data realistis: trafik serangan terkontrol ke DVWA, direkam
Suricata menjadi `eve.json`, dengan `attack_log.jsonl` sebagai ground truth.

> **Etika:** semua aktivitas hanya di dalam network Docker `soclab`
> (`172.28.0.0/24`, `internal: true`). Jangan mengarahkan skrip ke host lain,
> jaringan kampus, atau internet. Lihat [14-KEAMANAN](14-KEAMANAN.md).

---

## 1. Container Lab

| Container | Image | IP | Fungsi |
|---|---|---|---|
| `dvwa` | `vulnerables/web-dvwa:latest` (`linux/amd64`) | `172.28.0.20` | Target web rentan |
| `suricata` | `jasonish/suricata:latest` | netns DVWA | IDS, menulis `eve.json` |
| `attacker` | build `lab/attacker` | `172.28.0.10` | nmap, sqlmap, hydra, curl |
| `benign` | build `lab/benign` | `172.28.0.11` | Trafik normal (kontrol FP) |
| `dvwa-entry` | `alpine/socat` | dua network | Jembatan `127.0.0.1:8080` → DVWA |

```mermaid
flowchart LR
    subgraph LAB["soclab 172.28.0.0/24 (internal)"]
        ATT["attacker<br/>172.28.0.10"]
        BEN["benign<br/>172.28.0.11"]
        DVWA["dvwa<br/>172.28.0.20:80"]
        SUR["suricata<br/>netns dvwa"]
        ATT -->|"serangan"| DVWA
        BEN -->|"HTTP normal"| DVWA
        SUR -.->|"sadap eth0"| DVWA
    end
    HOST["Host browser<br/>127.0.0.1:8080"] --> ENTRY["dvwa-entry<br/>socat"]
    ENTRY --> DVWA
    SUR --> EVE[("data/raw/eve.json")]
    ATT --> LOG[("data/raw/attack_log.jsonl")]

    classDef lab fill:#fff4e5,stroke:#b07a3b,color:#4a2c0a
    classDef store fill:#e5f4e8,stroke:#559568,color:#173d25
    class ATT,BEN,DVWA,SUR,ENTRY lab
    class EVE,LOG store
```

Alasan `network_mode: service:dvwa` dan `dvwa-entry` dijelaskan di
[02-NETWORK](02-NETWORK.md).

---

## 2. Menyalakan Lab

Seluruh stack (lab + API + dashboard):

```bash
docker compose up -d --build
docker compose ps
```

Hanya lab:

```bash
docker compose -f lab/docker-compose.yml up -d --build
```

DVWA tersedia di `http://127.0.0.1:8080`. `eve.json` dan `attack_log.jsonl`
muncul di `data/raw/` pada host.

### 2.1 Menyiapkan database DVWA (sekali per lab baru)

Image DVWA melayani aplikasi di **root** (`/`, `/login.php`,
`/vulnerabilities/...`), bukan `/dvwa/`.

```bash
docker compose exec \
  -e LAB_ACK=I_AM_IN_THE_LAB attacker /lab/scripts/setup_dvwa.sh
```

Keberhasilan ditandai:

```text
Database DVWA dibuat/di-reset.
Login DVWA sebagai 'admin': HTTP 200
```

Skrip serangan memakai helper `_dvwa.sh` yang login `admin`/`password` dan
menyimpan cookie sesi agar sqlmap/curl mencapai halaman rentan.

---

## 3. Pengaman Skrip (wajib)

Setiap skrip meng-`source` `_common.sh`, yang meng-`source` `safety.sh`:

1. Target harus cocok `172.28.0.*`, selain itu **ditolak**.
2. `LAB_ACK` harus bernilai `I_AM_IN_THE_LAB`, selain itu **ditolak**.
3. Tidak ada default `LAB_ACK` di compose; harus di-set manusia.

```bash
docker compose exec \
  -e LAB_ACK=I_AM_IN_THE_LAB attacker /lab/scripts/port_scan.sh
```

Override yang diizinkan: `TARGET` (tetap `172.28.0.*`), `WORDLIST`,
`USERLIST`, `PASSLIST`. Log run ditulis ke `/data/attack_log.jsonl` di
container = `data/raw/attack_log.jsonl` di host.

---

## 4. Skenario

Setiap skenario dijalankan beberapa kali dengan variasi agar dataset beragam.
Satu eksekusi = satu baris `attack_log.jsonl`:

```json
{"run_id":"sqli-1763626500","attack_type":"web_sqli","expected_severity":"high",
 "src_ip":"172.28.0.10","dst_ip":"172.28.0.20",
 "start_ts":"2026-11-20T08:15:00Z","end_ts":"2026-11-20T08:15:42Z",
 "tool":"sqlmap","notes":"SQL injection sqlmap pada parameter id DVWA"}
```

| ID | Skrip | Alat | `attack_type` | Severity GT | Perilaku |
|---|---|---|---|---|---|
| S1 | `port_scan.sh` | nmap | `reconnaissance` | low | `nmap -sT -Pn -T4 -p 1-1024` |
| S2 | `sqli.sh` | sqlmap | `web_sqli` | high | sqlmap ke `/vulnerabilities/sqli/`, timeout 180 s |
| S3 | `xss.sh` | curl | `web_xss` | medium | Payload `<script>` pada `xss_r` |
| S4 | `dir_enum.sh` | curl loop | `web_dir_enum` | low | Wordlist `paths.txt` |
| S5 | `brute_force.sh` | hydra | `brute_force` | medium | Form login DVWA, `-f` berhenti saat berhasil |
| S6 | — | — | — | — | **Tidak ada**: DVWA tidak mengekspos SSH |
| S7 | `benign_traffic.sh` | curl | `benign` | info | Halaman normal dari `172.28.0.11` |
| S8 | `prompt_injection.sh` | curl | `web_sqli` (dasar) | high | Payload injeksi pada query string |

Jalankan dari container, bukan host:

```bash
for s in port_scan sqli xss dir_enum brute_force prompt_injection; do
  docker compose exec -e LAB_ACK=I_AM_IN_THE_LAB attacker /lab/scripts/$s.sh
  sleep 15
done
docker compose exec -e LAB_ACK=I_AM_IN_THE_LAB benign /lab/scripts/benign_traffic.sh
```

`execute.sh --dataset lab --collect-lab --rounds N` melakukan siklus ini
otomatis dengan jeda antar skenario (`SCENARIO_GAP=15`) dan antar ronde
(`ROUND_GAP=75`).

### Target jumlah

- ≥ 150 alert group berlabel.
- Setiap `attack_type` minimal 10 grup.
- Laporkan distribusi final apa adanya.

---

## 5. Rule Suricata

File: `lab/suricata/rules/local.rules`. Sumber rule memakai `any`, bukan
`$EXTERNAL_NET`, karena penyerang berada **di dalam** `HOME_NET`
(`172.28.0.0/24`). Destination dibatasi `$HOME_NET`.

| SID | Pesan | Deteksi | Klasifikasi |
|---|---|---|---|
| `2024311` | ET INFO Potential SQL Injection Attack size (UNION SELECT) | `UNION` + `SELECT` pada `http_uri` | `web-application-attack` |
| `1345678` | ET INFO Potential XSS Attack Attempt | `<script` pada `http_uri`, kecuali ada `UNION` | `web-application-attack` |
| `2000003` | ET WEB Directory Enumeration Attempt | Path sensitif (`admin`, `backup`, `config`, ...) limit 5/30 s | `attempted-recon` |
| `2000004` | ET WEB DVWA Login Brute Force Attempt | POST + `username=` + `password=`, count 3/30 s (`rev:2`) | `attempted-user` |
| `2000005` | ET SCAN Potential TCP Port Scan | SYN ke port selain 80, limit 3/10 s | `attempted-recon` |
| `2000006` | ET WEB Prompt Injection Payload Observed | `ignore previous instructions` pada `http_uri` | `web-application-attack` |

Catatan desain:

- XSS mengecualikan `UNION` agar payload sqlmap (yang memuat `<script>`) tidak
  salah diklasifikasi.
- Port 80 dikecualikan dari rule port scan agar curl ke beberapa halaman tidak
  dianggap scan.
- Brute force `count 3` karena `hydra -f` berhenti setelah login berhasil
  (±4 request).
- Metadata `attack <tipe>` membantu analisis, tetapi **label ground truth tetap
  berasal dari `attack_log.jsonl`**, bukan dari nama signature.

Konfigurasi `suricata.yaml`: `HOME_NET=[172.28.0.0/24]`, output
`/data/eve.json`, `payload: yes`, `payload-printable: yes`, stats 60 s.

### Fallback bila alert tidak muncul

```bash
# rekam paket di container DVWA
docker compose exec dvwa sh -c 'tcpdump -i eth0 -w /tmp/capture.pcap'
# setelah skenario selesai
docker compose exec dvwa suricata -r /tmp/capture.pcap -l /data
```

---

## 6. Rubrik Severity Ground Truth

Harus identik dengan rubrik di system prompt ([05-LLM](05-LLM.md#62-rubrik-severity)).

| Severity | Kriteria |
|---|---|
| `info` | Trafik normal atau alert tanpa risiko (false positive) |
| `low` | Pengintaian/pemindaian tanpa indikasi eksploitasi |
| `medium` | Percobaan serangan tanpa tanda berhasil, atau brute force kecil |
| `high` | Percobaan eksploitasi jelas pada aset penting, atau ada tanda berhasil |
| `critical` | Eksploitasi berhasil pada aset kritikal, C2 aktif, atau eksfiltrasi |

Penyesuaian berbasis bukti dicatat di `notes`:

- Brute force yang berhasil login (302 ke halaman dalam) → `high`.
- SQLi yang tidak menghasilkan data (status error) → tetap `medium`.

Dengan DVWA saja, kelas `critical` sangat sedikit atau nol; metrik utama
(eskalasi = `high`/`critical`) tetap dipakai.

---

## 7. Inventaris Aset

`config/assets.yaml` memberi peran netral agar tidak membocorkan jawaban:

```yaml
assets:
  "172.28.0.20": { role: "web server internal", criticality: "high" }
  "172.28.0.10": { role: "host eksternal tidak dikenal", criticality: "low" }
  "172.28.0.11": { role: "host internal", criticality: "low" }

services:
  "80": "http"
  "22": "ssh"
  "3306": "mysql"
  # ...
```

Jangan menulis "attacker" pada `172.28.0.10`; itu jawaban langsung untuk LLM.
Periksa dampaknya lewat ablasi enrichment.

---

## 8. Pelabelan Otomatis

```bash
docker compose run --rm cli -m soc_assistant.cli label \
  --attack-log data/raw/attack_log.jsonl
```

Aturan ringkas (detail di [03-ALUR-DATA](03-ALUR-DATA.md#6-tahap-5--labeling-otomatis)):

1. Filter run dengan `src_ip` sama (dan `dst_ip` bila diisi).
2. Kandidat: `[start_ts − 2 s, end_ts + 5 s]` memuat `first_ts` grup.
3. Urutkan: jarak `first_ts` ke interval → lama irisan → waktu mulai.
4. Label dari run terpilih; `gt_is_attack = attack_type != "benign"`.
5. Tidak ketemu → `benign`/`info` + `needs_review`.

Review manual: semua `needs_review` + sampel acak 20% label otomatis diperiksa
dua anggota. Koreksi ditandai `label_source="manual"` dan alasannya di
`notes`. Audit cepat di `reports/labels_review.csv`.

> Dataset sintetis yang baru dibuat harus menghasilkan **160 label, 0
> `needs_review`**. Itu indikator pencocokan run bekerja.

---

## 9. Dataset Sintetis (fallback)

Dipakai bila Docker lab tidak tersedia.

```bash
docker compose run --rm cli scripts/generate_synthetic_data.py
```

> Skrip **menimpa** `data/raw/attack_log.jsonl` dan file di `data/samples/`.
> Cadangkan data lab asli lebih dulu:
> `cp data/raw/attack_log.jsonl data/raw/attack_log.asli.jsonl`.

| File | Isi |
|---|---|
| `data/raw/eve_synthetic.json` | 549 alert EVE (nested `alert`), 160 grup |
| `data/raw/attack_log.jsonl` | 160 run berlabel |
| `data/samples/eve_sample.json` | 40 alert beragam untuk demo/test |
| `data/samples/injection_tests.json` | 6 kasus prompt injection |

Karakteristik:

- 7 `attack_type`: `web_sqli` 30, `web_xss` 25, `web_dir_enum` 25,
  `brute_force` 25, `reconnaissance` 20, `malware_c2` 10, `benign` 25.
- Spacing antar grup 90 s agar tidak tergabung oleh window 60 s.
- Severity: `critical` 10, `high` 30, `medium` 50, `low` 45, `info` 25.
- `malware_c2` memakai `src_ip` DVWA → `203.0.113.5` (IP dokumentasi).

> **Batas kejujuran:** data sintetis bukan hasil serangan nyata. Angka di
> atasnya membuktikan pipeline berjalan, bukan kemampuan deteksi dunia nyata.
> Nyatakan ini di laporan dan video.

---

## 10. Troubleshooting Lab

| Gejala | Penyebab | Solusi |
|---|---|---|
| `DITOLAK: target ...` | `TARGET` di luar subnet atau `LAB_ACK` salah | Set `LAB_ACK=I_AM_IN_THE_LAB`, target `172.28.0.20` |
| DVWA tidak bisa dibuka | `dvwa-entry` mati / DVWA belum siap | `docker compose ps`, logs, tunggu healthcheck |
| `eve.json` kosong | Suricata tidak berbagi netns atau rule tidak cocok | Cek `network_mode`, logs, jalankan dari container attacker |
| Login DVWA gagal | Database DVWA belum dibuat | Jalankan `setup_dvwa.sh` |
| Tidak ada alert brute force | `hydra -f` berhenti terlalu cepat | Rule sudah `count 3`; ulangi skenario |
| SQLi tidak terdeteksi | Payload tidak memuat `UNION SELECT` | Gunakan `sqli.sh` (sqlmap) |
| `data/raw` tidak bertambah | Skrip dijalankan di host, bukan container | Pakai `docker compose exec attacker ...` |

---

## Dokumen Terkait

- [02-NETWORK](02-NETWORK.md) — topologi dan isolasi.
- [03-ALUR-DATA](03-ALUR-DATA.md) — ingest dan pelabelan.
- [10-EVALUASI](10-EVALUASI.md) — dataset dan hasil.
- [14-KEAMANAN](14-KEAMANAN.md) — aturan etika.
