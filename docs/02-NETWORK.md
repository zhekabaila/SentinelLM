# 02 — Jaringan dan Topologi

Dokumen ini menjelaskan topologi Docker, subnet, port, isolasi, dan perjalanan
paket dari skrip serangan sampai menjadi `eve.json`.

---

## 1. Prinsip Jaringan

1. **Lab terisolasi total.** Network `soclab` memakai `internal: true`, sehingga
   container lab tidak memiliki rute keluar ke internet. Serangan tidak bisa
   keluar dari lab.
2. **Aplikasi tidak menyentuh lab.** `api`, `dashboard`, dan `cli` berada di
   network `default` (memiliki akses internet untuk provider cloud), dan
   **tidak** terhubung ke `soclab`.
3. **Host hanya membuka loopback.** DVWA `127.0.0.1:8080`, API
   `127.0.0.1:8000`, dashboard `127.0.0.1:8501`. Tidak ada bind ke `0.0.0.0`.
4. **Satu jalur data.** Lab menulis EVE dan attack log ke volume `./data/raw`;
   aplikasi membaca volume yang sama. Tidak ada API lab → aplikasi.
5. **Suricata menyadap interface DVWA.** Suricata memakai network namespace
   DVWA, jadi melihat semua trafik yang masuk ke `eth0` DVWA tanpa perlu
   span/mirror port.

---

## 2. Topologi

```mermaid
flowchart TB
    subgraph HOST["Host (macOS / Linux)"]
        BROWSER["Browser analis<br/>127.0.0.1"]
        OLLAMA["Ollama (opsional)<br/>localhost:11434"]
        DATA[("Volume ./data<br/>./reports")]
    end

    subgraph DEFAULT["Docker network: default (akses internet)"]
        API["soclab-api<br/>FastAPI :8000"]
        DASH["soclab-dashboard<br/>Streamlit :8501"]
        CLI["cli (one-shot)<br/>profil tools"]
        ENTRY["soclab-dvwa-entry<br/>socat :8080"]
    end

    subgraph SOCLAB["Docker network: soclab (internal: true, 172.28.0.0/24)"]
        DVWA["soclab-dvwa<br/>172.28.0.20:80"]
        SUR["soclab-suricata<br/>network_mode: service:dvwa"]
        ATT["soclab-attacker<br/>172.28.0.10"]
        BEN["soclab-benign<br/>172.28.0.11"]
    end

    CLOUD["Provider LLM cloud<br/>https://ai.databyte.co.id/v1"]

    BROWSER -->|"127.0.0.1:8080"| ENTRY
    BROWSER -->|"127.0.0.1:8000"| API
    BROWSER -->|"127.0.0.1:8501"| DASH
    ENTRY -->|"tcp-connect<br/>172.28.0.20:80"| DVWA

    ATT -->|"nmap / sqlmap / hydra / curl"| DVWA
    BEN -->|"HTTP normal"| DVWA
    SUR -.->|"menyadap eth0"| DVWA

    SUR -->|"eve.json"| DATA
    ATT -->|"attack_log.jsonl"| DATA
    API --- DATA
    DASH --- DATA
    CLI --- DATA

    API -->|"HTTPS + Bearer"| CLOUD
    API -.->|"host.docker.internal:11434"| OLLAMA

    classDef app fill:#e8eef9,stroke:#5476a8,color:#172b4d
    classDef labnet fill:#fff4e5,stroke:#b07a3b,color:#4a2c0a
    classDef store fill:#e5f4e8,stroke:#559568,color:#173d25
    classDef ext fill:#f3f3f3,stroke:#888,color:#333
    class API,DASH,CLI,ENTRY,SUR app
    class DVWA,ATT,BEN labnet
    class DATA store
    class CLOUD,OLLAMA,BROWSER ext
```

> `suricata` tidak memiliki IP sendiri karena `network_mode: "service:dvwa"`;
> container ini berbagi network namespace dengan `dvwa`. Konsekuensinya,
> Suricata melihat `eth0` yang sama dengan DVWA.

---

## 3. Tabel Network dan Container

### 3.1 Network

| Network | Driver | Internal | Subnet | Dipakai | Akses internet |
|---|---|---|---|---|---|
| `soclab` | bridge | **ya** | `172.28.0.0/24` | dvwa, suricata, attacker, benign, dvwa-entry | **tidak** |
| `default` (compose) | bridge | tidak | DHCP Docker | api, dashboard, cli, dvwa-entry | ya |

### 3.2 Container

| Container | Image | IP | Network | Port host | Fungsi |
|---|---|---|---|---|---|
| `soclab-dvwa` | `vulnerables/web-dvwa:latest` (`linux/amd64`) | `172.28.0.20` | `soclab` | — | Target web rentan |
| `soclab-dvwa-entry` | `alpine/socat:latest` | dua network | `soclab` + `default` | `127.0.0.1:8080` | Jembatan browser → DVWA |
| `soclab-suricata` | `jasonish/suricata:latest` | ikut DVWA | `service:dvwa` | — | IDS, keluaran EVE |
| `soclab-attacker` | build `lab/attacker` | `172.28.0.10` | `soclab` | — | Menjalankan skenario serangan |
| `soclab-benign` | build `lab/benign` | `172.28.0.11` | `soclab` | — | Trafik normal (kontrol FP) |
| `soclab-api` | `soc-assistant:local` | DHCP | `default` | `127.0.0.1:8000` | FastAPI |
| `soclab-dashboard` | `soc-assistant:local` | DHCP | `default` | `127.0.0.1:8501` | Streamlit |
| `cli` | `soc-assistant:local` | DHCP | `default` | — | Perintah one-shot |

Compose root memakai `name: lab`, sehingga nama project dan perintah lama
(`docker compose -f lab/docker-compose.yml exec ...`) tetap berlaku.

---

## 4. Mengapa Ada `dvwa-entry`?

Network `soclab` bertipe `internal: true`. Docker **tidak membuat NAT/port
mapping** untuk container di network internal, sehingga `ports:` pada `dvwa`
tidak akan berfungsi.

Solusinya container kecil `dvwa-entry` (`alpine/socat`) yang duduk di dua
network:

```text
browser → 127.0.0.1:8080 (host)
        → dvwa-entry:8080 (soclab + default)
        → socat tcp-connect:172.28.0.20:80
        → dvwa:80 (eth0, terlihat Suricata)
```

Karena bind hanya ke `127.0.0.1`, port tidak terbuka ke LAN. Karena koneksi
tetap menuju IP DVWA di `soclab`, trafiknya tetap melewati `eth0` DVWA dan
terekam Suricata.

> Tanpa `dvwa-entry`, DVWA hanya bisa diakses dari dalam container lab
> (`docker compose exec attacker curl http://172.28.0.20/`).

---

## 5. Perjalanan Paket Serangan

```mermaid
sequenceDiagram
    autonumber
    participant ATT as attacker (172.28.0.10)
    participant BR as Bridge soclab
    participant DVWA as dvwa (172.28.0.20:80)
    participant SUR as suricata (netns dvwa)
    participant VOL as ./data/raw

    ATT->>BR: TCP/HTTP ke 172.28.0.20:80
    BR->>DVWA: teruskan frame ke eth0 DVWA
    SUR->>DVWA: menyadap eth0 (passive)
    SUR->>SUR: cocokkan local.rules<br/>(http_uri, http_method, flags)
    SUR->>VOL: tulis eve.json (event_type=alert<br/>+ payload_printable + http)
    DVWA-->>ATT: respons HTTP (200/302/...)
```

Untuk trafik dari host melalui `dvwa-entry`, jalurnya:

```text
browser → socat (dvwa-entry) → 172.28.0.20:80 → eth0 DVWA → Suricata
```

Trafik ini juga terlihat oleh Suricata karena tetap masuk melalui interface
DVWA, bukan loopback container.

---

## 6. Konfigurasi Suricata

File: `lab/suricata/suricata.yaml`.

| Item | Nilai | Catatan |
|---|---|---|
| `HOME_NET` | `[172.28.0.0/24]` | Seluruh lab |
| `EXTERNAL_NET` | `!$HOME_NET` | Tidak dipakai rule lokal |
| `default-rule-path` | `/etc/suricata/rules` | Volume read-only dari `lab/suricata` |
| `rule-files` | `local.rules` | Rules lokal, bukan ET Open penuh |
| Mode | `-i eth0` | Interface DVWA |
| Output | `/data/eve.json` | Volume `../data/raw:/data` |
| Tipe log | `alert` dengan `payload: yes`, `payload-printable: yes` | Cukup untuk triase |
| Stats | interval 60 s | `stats.log` |

Rule lokal memakai sumber `any`, bukan `$EXTERNAL_NET`, karena penyerang
(`172.28.0.10`) berada **di dalam** `HOME_NET`. Destination tetap dibatasi
`$HOME_NET` agar hanya trafik menuju lab yang diperiksa.

Daftar SID dan isi rule ada di [09-LAB](09-LAB.md#4-rule-suricata).

### Fallback bila Suricata tidak melihat trafik

```bash
# 1) rekam paket di namespace/container DVWA
docker compose exec dvwa sh -c 'tcpdump -i eth0 -w /tmp/capture.pcap'

# 2) jalankan skenario serangan, hentikan tcpdump, lalu analisis offline
docker compose exec dvwa suricata -r /tmp/capture.pcap -l /data
```

Hasil `eve.json` tetap masuk ke volume `./data/raw`.

---

## 7. Port dan Akses Host

| Layanan | URL | Bind | Siapa yang boleh |
|---|---|---|---|
| DVWA | `http://127.0.0.1:8080` | loopback | Browser di host |
| API + Swagger | `http://127.0.0.1:8000/docs` | loopback | Browser/curl di host |
| Dashboard | `http://127.0.0.1:8501` | loopback | Browser di host |
| Ollama (opsional) | `http://localhost:11434` | host | Container via `host.docker.internal` |
| Provider cloud | `https://ai.databyte.co.id/v1` | keluar | Container `default` |

Cek status:

```bash
docker compose ps
curl -s http://127.0.0.1:8000/health | python3 -m json.tool
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8080/login.php
```

---

## 8. Egress dan Provider LLM

| Provider | Jalur | Konfigurasi |
|---|---|---|
| `ollama` | Container `api` → `host.docker.internal:11434` | `OLLAMA_URL=http://host.docker.internal:11434`; compose menambah `extra_hosts: host.docker.internal:host-gateway` |
| `openai_compat` | Container `api` → internet → `LLM_BASE_URL` | `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL` di `.env` |

Kontainer `cli` juga memakai network `default`, sehingga evaluasi dan triase
batch bisa memanggil cloud. Container lab **tidak** punya rute internet, jadi
tidak ada data lab yang bocor keluar melalui jalur serangan.

---

## 9. Volume

| Host | Container | Mode | Isi |
|---|---|---|---|
| `./data` | `/app/data` | rw | `soc.db`, `raw/eve.json`, `raw/attack_log.jsonl`, `samples/` |
| `./reports` | `/app/reports` | rw | Artefak evaluasi |
| `./src` | `/app/src` | ro | Kode aplikasi |
| `./dashboard` | `/app/dashboard` | ro | Dashboard |
| `./config` | `/app/config` | ro | `assets.yaml` |
| `./prompts` | `/app/prompts` | ro | Prompt |
| `./tests`, `./scripts` | `/app/...` | ro | Test & utilitas |
| `./data/raw` | `/data` (lab) | rw | EVE + attack log untuk Suricata/attacker |

Perubahan kode di host cukup diikuti `docker compose restart api dashboard`
karena source di-mount read-only. Perubahan dependensi butuh
`docker compose build`.

---

## 10. Troubleshooting Jaringan

| Gejala | Penyebab umum | Solusi |
|---|---|---|
| `127.0.0.1:8080` tidak bisa dibuka | `dvwa-entry` mati / DVWA belum siap | `docker compose ps`, `docker compose logs dvwa-entry`; tunggu healthcheck |
| DVWA bisa dibuka tetapi tidak ada alert | Suricata tidak berbagi netns / rule tidak cocok | `docker compose logs suricata`; pastikan `network_mode: service:dvwa` |
| `eve.json` kosong | Suricata belum menulis / rule tidak match | Cek `data/raw/eve.json`; jalankan skenario dari container attacker, bukan host |
| API `degraded` | DB atau provider LLM tidak sehat | `curl /health`; cek `.env`, API key, Ollama |
| Cloud `402` / `401` | Kuota habis / key salah | Verifikasi `GET {LLM_BASE_URL}/models` |
| Ollama tidak terjangkau | URL masih `localhost` di dalam container | Set `OLLAMA_URL=http://host.docker.internal:11434` |

---

## Dokumen Terkait

- [09-LAB](09-LAB.md) — container, skenario, dan pengaman skrip.
- [12-KONFIGURASI](12-KONFIGURASI.md) — `OLLAMA_URL`, `LLM_BASE_URL`, `DB_PATH`.
- [13-OPERASIONAL](13-OPERASIONAL.md) — perintah start/stop dan verifikasi.
- [14-KEAMANAN](14-KEAMANAN.md) — model ancaman dan isolasi.
