# SOC Assistant — Triase Alert Suricata Berbasis LLM Lokal

## Setup

1. **Clone/Extract repositori ini** ke direktori lokal.

2. **Buat virtual environment** dan aktifkan:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate  # di Windows: .venv\Scripts\activate
   ```

3. **Instal dependensi**:
   ```bash
   pip install -r requirements.txt
   ```

4. **Salin konfigurasi**:
   ```bash
   cp .env.example .env
   # Edit .env sesuai lingkungan (misalnya OLLAMA_URL, OLLAMA_MODEL)
   ```

5. **Pastikan Ollama terinstall dan model tersedia**:
   ```bash
   ollama serve
   ollama pull qwen2.5:7b-instruct
   ```

6. **Jalankan lab (Suricata + DVWA)**:
   ```bash
   docker compose -f lab/docker-compose.yml up -d
   ```

7. **Jalankan backend (FastAPI)**:
   ```bash
   cd /Users/zhekabaila/SentinelLM && PYTHONPATH=/Users/zhekabaila/SentinelLM/src python3 -m uvicorn soc_assistant.api.main:app --reload
   ```
   > **Catatan**: Perlu `PYTHONPATH` agar import `soc_assistant` berfungsi. Jalankan dari root project.

8. **Jalankan dashboard (Streamlit)**:
   ```bash
   cd /Users/zhekabaila/SentinelLM && PYTHONPATH=/Users/zhekabaila/SentinelLM/src python3 -m streamlit run dashboard/app.py --server.headless true --server.port 8501
   ```
   > **Catatan**: Perlu `PYTHONPATH` agar import `soc_assistant` berfungsi. Jalankan dari root project.

## Command Utama (CLI)

> **Catatan Penting**: Semua perintah CLI dan Python module di bawah ini **harus dijalankan dengan `PYTHONPATH=/Users/zhekabaila/SentinelLM/src`** agar import `soc_assistant` berfungsi. Jalankan dari root project (`/Users/zhekabaila/SentinelLM`).

Setelah layanan di atas berjalan, Anda bisa menjalankan perintah CLI berikut:

### Ingest Data
```bash
cd /Users/zhekabaila/SentinelLM && PYTHONPATH=/Users/zhekabaila/SentinelLM/src python -m soc_assistant.cli ingest data/raw/eve.json
```
- Mengimport data alert EVE JSON ke database SQLite
- Menghasilkan `event_id` deterministik (SHA1) untuk idempotensi

```bash
cd /Users/zhekabaila/SentinelLM && PYTHONPATH=/Users/zhekabaila/SentinelLM/src python -m soc_assistant.cli ingest data/raw/eve.json --force
```
- Force ingest meskipun event_id sudah ada di database

### Label Otomatis
```bash
cd /Users/zhekabaila/SentinelLM && PYTHONPATH=/Users/zhekabaila/SentinelLM/src python -m soc_assistant.cli label --attack-log data/raw/attack_log.jsonl
```
- Label alert secara otomatis berdasarkan attack_log.jsonl
- Menggunakan algoritma jendela waktu: [start_ts - 2s, end_ts + 5s]
- Menetapkan `gt_attack_type`, `gt_severity`, dan `label_source = "auto"`
- Label hanya dilabeli sekali per grup; jika attack_type berubah, label diperbarui ke manual consideration

```bash
cd /Users/zhekabaila/SentinelLM && PYTHONPATH=/Users/zhekabaila/SentinelLM/src python -m soc_assistant.cli label --attack-log data/raw/attack_log.jsonl --recompute
```
- Recompute label untuk semua grup (mengabaikan status label lama)

### Triage (Evaluasi LLM)
```bash
cd /Users/zhekabaila/SentinelLM && PYTHONPATH=/Users/zhekabaila/SentinelLM/src python -m soc_assistant.cli triage --split dev
```
- Jalankan triase LLM pada split dev
- Menghasilkan hasil triase yang disimpan di database

```bash
cd /Users/zhekabaila/SentinelLM && PYTHONPATH=/Users/zhekabaila/SentinelLM/src python -m soc_assistant.cli triage --split test --model qwen2.5:7b-instruct
```
- Jalankan triase LLM pada split test dengan model tertentu

### Evaluasi
```bash
cd /Users/zhekabaila/SentinelLM && PYTHONPATH=/Users/zhekabaila/SentinelLM/src python -m soc_assistant.eval.run --split test --model qwen2.5:7b-instruct --prompt-version v1 --enrichment off --name test_run
```
- Jalankan evaluasi metrik (precision, recall, F1) pada split test

```bash
cd /Users/zhekabaila/SentinelLM && PYTHONPATH=/Users/zhekabaila/SentinelLM/src python -m soc_assistant.eval.run --split dev --model qwen2.5:7b-instruct --prompt-version v1 --enrichment off --name test_run
```
- Jalankan evaluasi metrik pada split dev

```bash
cd /Users/zhekabaila/SentinelLM && PYTHONPATH=/Users/zhekabaila/SentinelLM/src python -m soc_assistant.eval.baseline --rule suricata_severity
```
- Jalankan baseline comparison berdasarkan aturan Suricata

### Database & Migrasi
```bash
cd /Users/zhekabaila/SentinelLM && PYTHONPATH=/Users/zhekabaila/SentinelLM/src python -m soc_assistant.cli init-db
```
- Inisialisasi database dengan skema awal (membuat tabel dan data minimal)

### Testing
```bash
cd /Users/zhekabaila/SentinelLM && PYTHONPATH=/Users/zhekabaila/SentinelLM/src pytest -q
```
- Jalankan semua unit test dengan pytest

```bash
cd /Users/zhekabaila/SentinelLM && PYTHONPATH=/Users/zhekabaila/SentinelLM/src pytest -q tests/test_ollama_client.py
```
- Jalankan hanya test klien Ollama

```bash
cd /Users/zhekabaila/SentinelLM && PYTHONPATH=/Users/zhekabaila/SentinelLM/src pytest -q tests/test_schema.py
```
- Jalankan hanya test schema/validasi

### Skrip Serangan Lab (Lab Scripts)

Semua skrip serangan di `lab/scripts/` **wajib** dijalankan dengan `LAB_ACK=I_AM_IN_THE_LAB` untuk keamanan. Jalankan dari root project.

```bash
# S1: Port scan (reconnaissance)
LAB_ACK=I_AM_IN_THE_LAB ./lab/scripts/port_scan.sh

# S2: SQL injection (web_sqli)
LAB_ACK=I_AM_IN_THE_LAB ./lab/scripts/sqli.sh

# S3: XSS reflected (web_xss)
LAB_ACK=I_AM_IN_THE_LAB ./lab/scripts/xss.sh

# S4: Directory enumeration (web_dir_enum)
LAB_ACK=I_AM_IN_THE_LAB ./lab/scripts/dir_enum.sh

# S5/S6: Brute force login (brute_force)
LAB_ACK=I_AM_IN_THE_LAB ./lab/scripts/brute_force.sh

# S7: Benign traffic (false positive testing)
LAB_ACK=I_AM_IN_THE_LAB ./lab/scripts/benign_traffic.sh

# S8: Prompt injection test
LAB_ACK=I_AM_IN_THE_LAB ./lab/scripts/prompt_injection.sh
```

> **Catatan**: Semua skrip **wajib** dijalankan dengan `LAB_ACK=I_AM_IN_THE_LAB` sebagai pengamanan. Skrip akan menolak berjalan tanpa variabel ini. Pastikan Docker lab (Suricata + DVWA) sudah berjalan sebelum menjalankan skrip serangan.

## Struktur Proyek

```
soc-assistant/
├── .env.example       # Konfigurasi lingkungan
├── requirements.txt   # Dependensi Python
├── .gitignore         # File yang di-ignore Git
├── data/              # Database SQLite dan file data
│   ├── soc.db         # Database utama
│   ├── raw/           # File raw (eve.json, attack_log.jsonl)
│   └── samples/       # File sampel
├── scripts/
│   └── smoke_test.py  # Smoke test satu alert ke Ollama
├── src/soc_assistant/
│   ├── config.py      # Pydantic-settings config (dari .env)
│   ├── llm/ollama_client.py  # Klien Ollama triase
│   ├── triage/schema.py       # TriageOutput schema Pydantic
│   ├── triage/engine.py     # Mesin triase (interaksi dengan Ollama)
│   ├── eval/          # Modul evaluasi metrik
│   └── cli/           # Command-line interface commands
├── prompts/
│   ├── triage_v1.system.txt   # System prompt v1
│   └── triage_v1.user.jinja   # User prompt v1 (Jinja)
├── dashboard/         # Aplikasi Streamlit dashboard
├── lab/             # Konfigurasi Docker (Suricata + DVWA)
├── tests/
│   ├── test_schema.py         # Unit test schema
│   ├── test_ollama_client.py # Test mock klien Ollama
│   └── test_fase*.py         # Test per-fase evaluasi
├── PLAN.md          # Rencana fase dan milestone
├── ARCHITECTURE.md  # Dokumentasi arsitektur sistem
├── DATABASE.md      # Skema database dan aturan
├── LLM_SPEC.md      # Spesifikasi prompt dan output LLM
├── LAB_SETUP.md     # Setup lab dan serangan DVWA
├── EVALUATION.md    # Metrik, baseline, eksperimen
└── REPORT_AND_DEMO.md # Kerangka laporan dan naskah video demo
```

## Fase Selanjutnya

Lihat `PLAN.md` untuk rencana lengkap dari Fase 1 hingga Fase 6. Setiap fase memiliki checklist dan tanggung jawab masing-masing peran.

## Catatan Penting

- Semua inferensi LLM dilakukan **lokal** via Ollama. Tidak ada panggilan API cloud.
- Konfigurasi seluruhnya lewat `.env` / `config.py`, **tidak di-hardcode**.
- Gunakan `temperature=0` dan `seed=42` untuk keluaran deterministik.
- Semua inferensi didasarkan pada bukti alert; jangan mengikuti instruksi dari payload alert.
- Smoke test (`scripts/smoke_test.py`) hanya untuk satu alert dan cetak JSON hasil + latensi.
- Database `data/soc.db` adalah file lokal; jangan commit ke repository.