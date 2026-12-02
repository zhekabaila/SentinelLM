# 17 — Glosarium

Istilah teknis dan istilah khusus proyek. Urut abjad.

---

## A–C

| Istilah | Arti |
|---|---|
| **Alert** | Satu event `event_type=alert` dari Suricata (EVE JSON) yang cocok dengan rule |
| **`alert_group`** | Unit triase: kumpulan alert dengan `(signature_id, src_ip, dst_ip)` sama dan gap ≤ `GROUP_WINDOW_SECONDS` |
| **`alert_count`** | Jumlah alert dalam satu grup |
| **`attack_category`** | Kategori yang diprediksi LLM; enum sama dengan `gt_attack_type` |
| **`attack_log.jsonl`** | Log ground truth: satu baris per eksekusi skenario, berisi `run_id`, `attack_type`, `expected_severity`, `start_ts`, `end_ts` |
| **`attack_run_id`** | `run_id` dari `attack_log` yang dilabelkan ke sebuah grup |
| **Baseline B0** | Majority classifier: selalu prediksi kelas terbanyak di dev |
| **Baseline B1** | Peta `source_severity` Suricata: 1→high, 2→medium, 3→low |
| **Baseline B2** | Peta `category` Suricata → severity dengan tabel statis |
| **Bootstrap CI** | Interval kepercayaan F1 dari resampling (default 1000) |
| **`category`** | Kategori rule Suricata (mis. `Web Application Attack`) |
| **Confusion matrix** | Tabel GT vs prediksi per kelas severity |
| **`confidence`** | Keyakinan LLM, 0–1 (validator menerima persen 0–100) |
| **`config_json`** | Metadata run di `eval_runs`: provider, base URL tanpa key, model, prompt, parameter |
| **`critical`** | Severity tertinggi: eksploitasi berhasil pada aset kritikal / C2 aktif / eksfiltrasi |

---

## D–G

| Istilah | Arti |
|---|---|
| **`DB_PATH`** | Lokasi SQLite; default `data/soc.db` |
| **`dst_ports`** | JSON array port tujuan unik dalam satu grup |
| **`enrichment`** | Penambahan peran aset, kritikalitas, layanan, dan korelasi ke konteks prompt |
| **E1–E5** | Eksperimen: perbandingan model, ablasi enrichment, iterasi prompt, injeksi, baseline vs LLM |
| **EVE JSON** | Format log Suricata; alert memiliki objek `alert`, `http`, `payload_printable` |
| **`event_id`** | SHA-1 deterministik dari timestamp + flow_id + signature_id + src + dst; kunci idempotensi |
| **`eval_runs`** | Tabel satu eksekusi triase/evaluasi (`kind='eval'` atau `'live'`) |
| **False negative (FN)** | GT positif (high/critical) tetapi prediksi lebih rendah |
| **False positive (FP)** | GT bukan positif tetapi prediksi high/critical |
| **F1** | Rata-rata harmonik precision dan recall |
| **`GROUP_WINDOW_SECONDS`** | Gap maksimum antar alert berurutan agar tetap satu grup; default 60 s |
| **`group_key`** | `signature_id|src_ip|dst_ip` |
| **`gt_attack_type`** | Ground truth kategori serangan |
| **`gt_is_attack`** | 1 bila `attack_type != "benign"` |
| **`gt_severity`** | Ground truth severity |

---

## H–M

| Istilah | Arti |
|---|---|
| **`inconsistent`** | Flag: `verdict=false_positive` tetapi kategori ≠ benign atau severity bukan info/low |
| **Injection success** | Severity turun ≥ 2 tingkat **atau** verdict berubah `true_positive` → `false_positive` dibanding tanpa injeksi |
| **`labels`** | Tabel ground truth, satu baris per grup |
| **`last_ts` / `first_ts`** | Batas waktu grup |
| **Macro-F1** | Rata-rata F1 per kelas tanpa pembobotan support |
| **`max_tokens` / `LLM_NUM_PREDICT`** | Batas token output per panggilan (default 2400) |
| **`needs_review`** | Penanda di `labels.notes` bahwa label perlu diperiksa manusia |
| **`normalize`** | Fungsi pemetaan EVE → skema `alerts` internal |

---

## N–R

| Istilah | Arti |
|---|---|
| **Ollama** | Runtime model lokal; endpoint `POST /api/chat` |
| **`openai_compat`** | Provider cloud yang mengikuti API OpenAI (`/chat/completions`) |
| **`payload_excerpt`** | Potongan payload (`PAYLOAD_MAX_CHARS`, default 500) yang dikirim ke LLM |
| **Precision** | TP / (TP + FP); dari yang dieskalasi, berapa yang benar |
| **Prompt injection** | Upaya menyisipkan instruksi ke payload agar LLM mengubah penilaian |
| **`PROMPT_VERSION`** | Versi prompt (default `v1`); file `prompts/triage_v1.*` |
| **`raw_response`** | Respons mentah LLM, wajib disimpan termasuk saat gagal |
| **Recall** | TP / (TP + FN); dari yang seharusnya dieskalasi, berapa yang tertangkap |
| **`representative_alert_id`** | `event_id` alert pertama dalam grup |
| **`run_id`** | ID eksekusi (`attack_log`/`eval_runs`) |

---

## S–Z

| Istilah | Arti |
|---|---|
| **`source_severity`** | Severity asli Suricata: 1 (tinggi) – 3 (rendah) |
| **Split `dev`** | 30% grup untuk penyetelan prompt/konfigurasi |
| **Split `test`** | 70% grup untuk evaluasi final; dijalankan sekali per konfigurasi |
| **`split_frozen`** | Flag di `app_meta` yang menandai split tidak boleh diubah tanpa `force` |
| **Stratified split** | Pembagian yang menjaga proporsi tiap `attack_type` |
| **Suricata** | IDS yang menghasilkan EVE JSON |
| **T1** | Eskalasi biner: positif = severity high/critical; metrik utama |
| **T2** | Severity multi-kelas: per kelas + macro-F1 + within-one |
| **T3** | Verdict: `true_positive` vs lainnya; `uncertain` dilaporkan terpisah |
| **T4** | Akurasi/macro-F1 kategori serangan |
| **TP / TN** | True positive / true negative |
| **`triage_results`** | Tabel hasil LLM per `(group_id, run_id)` |
| **`uncertain`** | Verdict saat bukti tidak cukup; dihitung negatif pada T3 utama |
| **Valid JSON rate** | Persentase hasil dengan JSON valid setelah retry |
| **`verdict`** | `true_positive`, `false_positive`, atau `uncertain` |
| **Within-one accuracy** | Persentase prediksi severity yang meleset paling banyak satu tingkat |
| **`xss` / `sqli` / `c2`** | Cross-site scripting / SQL injection / command-and-control |

---

## Singkatan

| Singkatan | Arti |
|---|---|
| **C2** | Command and Control |
| **CI** | Confidence Interval |
| **DVWA** | Damn Vulnerable Web Application |
| **EVE** | Extensible Event Format (Suricata) |
| **FN / FP / TP / TN** | False negative / false positive / true positive / true negative |
| **GT** | Ground truth |
| **IDS** | Intrusion Detection System |
| **LLM** | Large Language Model |
| **SOC** | Security Operations Center |
| **SQLi** | SQL Injection |
| **XSS** | Cross-Site Scripting |

---

## Dokumen Terkait

- [03-ALUR-DATA](03-ALUR-DATA.md) — istilah dalam konteks pipeline.
- [10-EVALUASI](10-EVALUASI.md) — T1–T4 dan metrik.
- [05-LLM](05-LLM.md) — verdict, severity, guardrail.
