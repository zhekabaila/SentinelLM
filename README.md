# SOC Assistant — Triase Alert Suricata Berbasis LLM Lokal

## Setup

1. **Clone/Extract repositori ini** ke direktori lokal.

2. **Buat virtual environment** dan aktifkan:
   ```bash
   python -m venv .venv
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

6. **Jalankan smoke test**:
   ```bash
   python scripts/smoke_test.py
   ```

## Struktur Penting

```
soc-assistant/
├── .env.example       # Konfigurasi lingkungan
├── requirements.txt   # Dependensi Python
├── .gitignore         # File yang di-ignore Git
├── src/soc_assistant/
│   ├── config.py      # Pydantic-settings config
│   ├── llm/ollama_client.py  # Klien Ollama triase
│   └── triage/schema.py       # TriageOutput schema
├── prompts/
│   ├── triage_v1.system.txt   # System prompt v1
│   └── triage_v1.user.jinja   # User prompt v1 (Jinja)
├── scripts/
│   └── smoke_test.py          # Smoke test satu alert
└── tests/
    ├── test_schema.py         # Unit test schema
    └── test_ollama_client.py # Test mock klien Ollama
```

## Fase Selanjutnya

Lihat `PLAN.md` untuk rencana lengkap dari Fase 1 hingga Fase 6. Setiap fase memiliki checklist dan tanggung jawab masing-masing peran.

## Catatan

- Semua inferensi LLM dilakukan **lokal** via Ollama. Tidak ada panggilan API cloud.
- Konfigurasi seluruhnya lewat `.env` / `config.py`, **tidak di-hardcode**.
- Gunakan `temperature=0` dan `seed=42` untuk keluaran deterministik.