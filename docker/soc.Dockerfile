# Image aplikasi SOC Assistant (FastAPI + Streamlit + CLI).
#
# Dipakai oleh service `api`, `dashboard`, dan `cli` pada docker-compose.yml.
# Build dari root repo:
#   docker compose build
#
# Catatan:
# - Dependensi di-install lebih dulu agar layer cache tidak batal setiap kali
#   kode berubah.
# - Paket dipasang editable (`pip install -e .`) supaya `src/` bisa di-mount
#   read-only saat runtime tanpa perlu rebuild.
# - Berjalan sebagai root agar bisa menulis ke bind mount `./data` dan
#   `./reports` di semua platform (macOS/Linux).

FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    MPLBACKEND=Agg \
    STREAMLIT_SERVER_HEADLESS=true \
    STREAMLIT_BROWSER_GATHER_USAGE_STATS=false

WORKDIR /app

COPY requirements.txt ./requirements.txt
RUN python -m pip install --no-cache-dir -r requirements.txt

COPY pyproject.toml README.md ./
COPY src ./src
RUN python -m pip install --no-cache-dir -e . --no-deps

# Kode dashboard + aset prompt/konfigurasi. Saat runtime `src`, `dashboard`,
# `prompts`, dan `config` di-mount read-only dari host (lihat compose), jadi
# perubahan kode cukup `docker compose restart api dashboard`.
COPY dashboard ./dashboard
COPY config ./config
COPY prompts ./prompts

EXPOSE 8000 8501

# Default: backend API. Service `dashboard` menimpa CMD ini di compose.
CMD ["python", "-m", "uvicorn", "soc_assistant.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
