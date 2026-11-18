"""Konfigurasi terpusat SOC Assistant.

Semua nilai dibaca dari `.env` / environment. Tidak ada URL, model, batas
payload, atau path database yang di-hardcode di modul lain.
"""

from pathlib import Path
from typing import Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Root repo: src/soc_assistant/config.py -> parents[2]
PROJECT_ROOT = Path(__file__).resolve().parents[2]

PROVIDER_OLLAMA = "ollama"
PROVIDER_OPENAI_COMPAT = "openai_compat"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="", extra="ignore")

    # ------------------------------------------------------------------
    # Provider LLM (ollama | openai_compat)
    # ------------------------------------------------------------------
    LLM_PROVIDER: str = Field(default=PROVIDER_OLLAMA, alias="LLM_PROVIDER")
    # Dipakai hanya saat provider = openai_compat. Base URL harus memuat /v1
    # (atau path versi lain yang dipakai provider).
    LLM_BASE_URL: str = Field(
        default="https://ai.databyte.co.id/v1", alias="LLM_BASE_URL"
    )
    LLM_API_KEY: str = Field(default="", alias="LLM_API_KEY")
    LLM_MODEL: str = Field(default="deepseek/deepseek-v4.1-flash", alias="LLM_MODEL")
    LLM_TIMEOUT_SECONDS: int = Field(default=120, alias="LLM_TIMEOUT_SECONDS")

    # ------------------------------------------------------------------
    # Ollama (tetap kompatibel untuk provider lokal)
    # ------------------------------------------------------------------
    OLLAMA_URL: str = Field(default="http://localhost:11434", alias="OLLAMA_URL")
    OLLAMA_MODEL: str = Field(default="qwen2.5:7b-instruct", alias="OLLAMA_MODEL")
    OLLAMA_TIMEOUT_SECONDS: int = Field(default=300, alias="OLLAMA_TIMEOUT_SECONDS")

    # ------------------------------------------------------------------
    # Parameter inferensi (berlaku untuk kedua provider)
    # ------------------------------------------------------------------
    LLM_TEMPERATURE: float = Field(default=0, alias="LLM_TEMPERATURE")
    LLM_SEED: int = Field(default=42, alias="LLM_SEED")
    LLM_NUM_CTX: int = Field(default=4096, alias="LLM_NUM_CTX")
    LLM_NUM_PREDICT: int = Field(default=1200, alias="LLM_NUM_PREDICT")
    PROMPT_VERSION: str = Field(default="v1", alias="PROMPT_VERSION")
    ENRICHMENT: str = Field(default="on", alias="ENRICHMENT")
    GROUP_WINDOW_SECONDS: int = Field(default=60, alias="GROUP_WINDOW_SECONDS")
    PAYLOAD_MAX_CHARS: int = Field(default=500, alias="PAYLOAD_MAX_CHARS")
    DB_PATH: str = Field(default="data/soc.db", alias="DB_PATH")
    OUTPUT_LANGUAGE: str = Field(default="id", alias="OUTPUT_LANGUAGE")

    # Path inventaris aset dan peta layanan (relatif terhadap root repo).
    ASSETS_PATH: str = Field(default="config/assets.yaml", alias="ASSETS_PATH")
    SPLIT_SEED: int = Field(default=42, alias="SPLIT_SEED")
    SPLIT_DEV_RATIO: float = Field(default=0.3, alias="SPLIT_DEV_RATIO")

    # ------------------------------------------------------------------
    def llm_provider(self, provider: Optional[str] = None) -> str:
        """Nama provider yang dinormalisasi: ``ollama`` atau ``openai_compat``."""
        value = str(provider or self.LLM_PROVIDER or PROVIDER_OLLAMA).strip().lower()
        if value in {
            "openai_compat",
            "openai-compatible",
            "openai",
            "databyte",
            "cloud",
        }:
            return PROVIDER_OPENAI_COMPAT
        return PROVIDER_OLLAMA

    def default_model(self, provider: Optional[str] = None) -> str:
        """Model default sesuai provider aktif."""
        if self.llm_provider(provider) == PROVIDER_OPENAI_COMPAT:
            return self.LLM_MODEL
        return self.OLLAMA_MODEL

    def default_base_url(self, provider: Optional[str] = None) -> str:
        """Base URL default sesuai provider aktif (tanpa API key)."""
        if self.llm_provider(provider) == PROVIDER_OPENAI_COMPAT:
            return self.LLM_BASE_URL
        return self.OLLAMA_URL

    def default_timeout(self, provider: Optional[str] = None) -> int:
        """Timeout default sesuai provider aktif."""
        if self.llm_provider(provider) == PROVIDER_OPENAI_COMPAT:
            return self.LLM_TIMEOUT_SECONDS
        return self.OLLAMA_TIMEOUT_SECONDS

    def resolved_db_path(self) -> Path:
        """Kembalikan path DB absolut (relatif terhadap root repo)."""
        path = Path(self.DB_PATH)
        return path if path.is_absolute() else PROJECT_ROOT / path

    def resolved_path(self, value: str) -> Path:
        """Resolve path konfigurasi relatif terhadap root repo."""
        path = Path(value)
        return path if path.is_absolute() else PROJECT_ROOT / path


# Singleton instance
settings = Settings()
