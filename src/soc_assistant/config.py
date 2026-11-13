from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="")

    OLLAMA_URL: str = Field(default="http://localhost:11434", alias="OLLAMA_URL")
    OLLAMA_MODEL: str = Field(default="qwen2.5:7b-instruct", alias="OLLAMA_MODEL")
    OLLAMA_TIMEOUT_SECONDS: int = Field(default=120, alias="OLLAMA_TIMEOUT_SECONDS")
    LLM_TEMPERATURE: float = Field(default=0, alias="LLM_TEMPERATURE")
    LLM_SEED: int = Field(default=42, alias="LLM_SEED")
    LLM_NUM_CTX: int = Field(default=4096, alias="LLM_NUM_CTX")
    PROMPT_VERSION: str = Field(default="v1", alias="PROMPT_VERSION")
    ENRICHMENT: str = Field(default="on", alias="ENRICHMENT")
    GROUP_WINDOW_SECONDS: int = Field(default=60, alias="GROUP_WINDOW_SECONDS")
    PAYLOAD_MAX_CHARS: int = Field(default=500, alias="PAYLOAD_MAX_CHARS")
    DB_PATH: str = Field(default="data/soc.db", alias="DB_PATH")
    OUTPUT_LANGUAGE: str = Field(default="id", alias="OUTPUT_LANGUAGE")


# Singleton instance
settings = Settings()