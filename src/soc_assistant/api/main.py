"""Aplikasi FastAPI SOC Assistant.

Semua route berada di root (tanpa prefix) sesuai ``ARCHITECTURE.md``.
CORS hanya mengizinkan origin lokal agar dashboard/browser lokal bisa
memanggil API tanpa membuka akses ke jaringan lain.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from soc_assistant.api.routes import router
from soc_assistant.config import settings
from soc_assistant.db.schema import init_db

LOCAL_ORIGINS = [
    "http://localhost",
    "http://localhost:8501",
    "http://127.0.0.1",
    "http://127.0.0.1:8501",
    "http://localhost:8000",
    "http://127.0.0.1:8000",
]


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Pastikan skema database siap sebelum aplikasi melayani permintaan."""
    init_db()
    yield


app = FastAPI(
    title="SOC Assistant API",
    description="API untuk triase alert Suricata berbasis LLM lokal",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=LOCAL_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

app.include_router(router)


@app.get("/")
def root() -> dict[str, object]:
    """Informasi singkat API."""
    return {
        "message": "SOC Assistant API",
        "version": "0.1.0",
        "docs": "/docs",
        "model": settings.default_model(),
        "provider": settings.llm_provider(),
        "prompt_version": settings.PROMPT_VERSION,
        "enrichment": settings.ENRICHMENT,
    }
