"""Konfigurasi terpusat SOC Assistant.

Semua nilai dibaca dari `.env` / environment. Tidak ada URL, model, batas
payload, atau path database yang di-hardcode di modul lain.
"""

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Root repo: src/soc_assistant/config.py -> parents[2]
PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="", extra="ignore")

    OLLAMA_URL: str = Field(default="http://localhost:11434", alias="OLLAMA_URL")
    OLLAMA_MODEL: str = Field(default="qwen2.5:7b-instruct", alias="OLLAMA_MODEL")
    OLLAMA_TIMEOUT_SECONDS: int = Field(default=120, alias="OLLAMA_TIMEOUT_SECONDS")
    LLM_TEMPERATURE: float = Field(default=0, alias="LLM_TEMPERATURE")
    LLM_SEED: int = Field(default=42, alias="LLM_SEED")
    LLM_NUM_CTX: int = Field(default=4096, alias="LLM_NUM_CTX")
    LLM_NUM_PREDICT: int = Field(default=600, alias="LLM_NUM_PREDICT")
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
