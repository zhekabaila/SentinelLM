# 11 — Testing

Test suite adalah pengaman regresi. Semua test memakai database sementara dan
**tidak pernah** menyentuh `data/soc.db` produksi.

- **Konfigurasi:** `pyproject.toml` → `pythonpath = ["src", "."]`,
  `testpaths = ["tests"]`
- **Jumlah:** **125 test** (hasil `pytest --collect-only`)
- **Runner:** `pytest` di dalam image Docker

---

## 1. Menjalankan

```bash
# cara utama (semua dependensi ada di image)
docker compose run --rm cli -m pytest -q

# satu file
docker compose run --rm cli -m pytest -q tests/test_grouping.py

# satu test
docker compose run --rm cli -m pytest -q tests/test_labeling.py::test_x

# hanya mengumpulkan
docker compose run --rm cli -m pytest -q --collect-only
```

Host tidak perlu venv; paket di-install editable di image
(`pip install -e .`).

---

## 2. Peta Test

| File | Jumlah | Fokus |
|---|---|---|
| `test_api.py` | 9 | Endpoint FastAPI via `TestClient`, error handling |
| `test_cli.py` | 4 | Subcommand CLI dan output |
| `test_config_db.py` | 6 | Settings, path, koneksi PRAGMA, migrasi |
| `test_enrich_prompt.py` | 9 | Enrichment on/off, sanitasi prompt, rendering |
| `test_eval_pipeline.py` | 7 | Evaluasi end-to-end di DB sementara |
| `test_grouping.py` | 6 | Window, kunci, idempotensi, persist |
| `test_injection.py` | 4 | Harness injeksi, definisi success, artefak |
| `test_labeling.py` | 8 | Attack log, run terdekat, split beku |
| `test_metrics.py` | 7 | Fungsi metrik murni, edge case |
| `test_model_comparison.py` | 2 | Pemisahan run/provider di CSV |
| `test_normalize_ingest.py` | 8 | Parse EVE, normalisasi, idempotensi |
| `test_ollama_client.py` | 10 | Request Ollama, retry, validasi |
| `test_openai_compat_client.py` | 18 | Request cloud, 429, 401, `response_format`, `finish_reason` |
| `test_report_data.py` | 3 | `scripts/build_report_data.py` |
| `test_schema.py` | 8 | `TriageOutput`, enum, confidence persen |
| `test_triage_service.py` | 8 | Cache, batch, error per grup |
| **Total** | **125** | |

`conftest.py` dan `helpers.py` bukan test; keduanya menyediakan fixture dan
pembangun data.

---

## 3. Fixture (`tests/conftest.py`)

| Fixture | Isi |
|---|---|
| `force_local_provider` (autouse) | Memaksa `settings.LLM_PROVIDER="ollama"` agar test tidak memanggil cloud dari `.env` |
| `db_path` | DB sementara `tmp_path/test.db`, `init_db()` |
| `conn` | Koneksi DB sementara, ditutup setelah test |
| `sample_events` | Isi `data/samples/eve_sample.json` |

`helpers.py` menyediakan:

| Helper | Kegunaan |
|---|---|
| `iso(dt)` | Format timestamp ISO UTC dengan milidetik |
| `make_event(**kwargs)` | Event EVE sintetis lengkap |
| `add_group(conn, **kwargs)` | Insert `alert_groups` untuk skenario test |
| (lainnya) | Insert label/triage/run sesuai kebutuhan test |

---

## 4. Pola Test Penting

### 4.1 Fake LLM client

Test triase tidak memanggil provider sungguhan. Pola yang dipakai:

```python
class FakeClient:
    provider = "ollama"
    model = "fake"

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = 0

    def triage(self, system_prompt, user_prompt, *, model=None):
        self.calls += 1
        return self.responses.pop(0)

    def check_health(self):
        return {"ok": True, "provider": self.provider, "model": self.model}
```

Lalu `TriageEngine(client=FakeClient([...]))` atau
`triage_group(..., client=FakeClient([...]))`.

### 4.2 HTTP palsu untuk klien provider

`test_ollama_client.py` dan `test_openai_compat_client.py` memakai `httpx`
mock/transport palsu untuk memverifikasi:

- URL, header `Authorization`, dan body request.
- Retry pada 429 (backoff, `Retry-After`), 5xx, timeout.
- Berhenti pada 401/403.
- `response_format` ditolak → retry tanpa `response_format`.
- `finish_reason=length` → `max_tokens` naik.
- `refusal`/`content_filter` → `valid_json=0`.
- API key tidak bocor ke `raw_response`.

### 4.3 Test API

`TestClient(app)` dengan DB sementara:

- `/health` mengembalikan struktur yang diharapkan.
- `/groups` memfilter status/severity.
- `/groups/{id}` 404 untuk ID tidak ada.
- `/feedback` 404 untuk `triage_result_id` tidak ada.
- Validasi `422` untuk enum/regex yang salah.

### 4.4 Test regresi pelabelan

`test_labeling.py` memuat regresi penting: ketika dua run berdekatan (SQLi
selesai, XSS mulai), grup harus menempel ke run **terdekat**, bukan run paling
awal. Test ini melindungi `_match_runs`.

### 4.5 Test metrik

`test_metrics.py` memakai data kecil buatan tangan sehingga TP/FP/FN/TN dapat
dihitung manual. Kasus tepi: tidak ada positif, prediksi kosong, `uncertain`,
confidence persen.

---

## 5. Aturan Menulis Test

Sesuai `AGENTS.md`:

1. Setiap fitur baru minimal satu test.
2. Test tidak boleh bergantung pada provider cloud atau `.env`.
3. Test tidak boleh menulis ke `data/soc.db`.
4. Untuk waktu, gunakan timestamp tetap (`BASE_TS`) — jangan `now()` kecuali
   menguji perilaku waktu.
5. Nama test deskriptif; komentar singkat bila logika tidak jelas.
6. Jalankan seluruh suite sebelum commit.

---

## 6. Interpretasi Kegagalan Umum

| Gejala | Kemungkinan penyebab |
|---|---|
| `ModuleNotFoundError: soc_assistant` | Menjalankan `pytest` di host tanpa paket; pakai `docker compose run --rm cli` |
| Test memanggil cloud | Fixture `force_local_provider` tidak aktif / test membuat klien eksplisit |
| `database is locked` | Test membuka koneksi yang tidak ditutup; pakai fixture `conn` |
| Test label gagal | Perubahan `_match_runs` atau timestamp helper |
| Test injeksi gagal | Payload/definisi success berubah; cek `reports/injection_*.json` |
| Test `report_data` gagal | Perubahan nama kolom CSV/`REPORT_DATA.md` |

---

## Dokumen Terkait

- [06-MODUL-KODE](06-MODUL-KODE.md) — modul yang diuji.
- [10-EVALUASI](10-EVALUASI.md) — evaluasi model, bukan test kode.
- [13-OPERASIONAL](13-OPERASIONAL.md) — menjalankan perintah di Docker.
