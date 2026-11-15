"""Pemilihan provider LLM berdasarkan konfigurasi ``.env``.

``LLM_PROVIDER=ollama`` (default) memakai model lokal, sedangkan
``LLM_PROVIDER=openai_compat`` memakai endpoint cloud OpenAI-compatible.
Keduanya memenuhi kontrak :class:`LLMClient`, jadi kode triase tidak perlu
tahu provider mana yang aktif.
"""

from __future__ import annotations

from typing import Any, Optional

from soc_assistant.config import (
    PROVIDER_OLLAMA,
    PROVIDER_OPENAI_COMPAT,
    settings,
)
from soc_assistant.llm.base import LLMClient
from soc_assistant.llm.ollama_client import OllamaClient
from soc_assistant.llm.openai_compat_client import OpenAICompatClient

__all__ = [
    "LLMClient",
    "create_client",
    "llm_metadata",
    "normalize_provider",
    "provider_label",
]


def normalize_provider(provider: Optional[str] = None) -> str:
    """Kembalikan ``"ollama"`` atau ``"openai_compat"``."""
    return settings.llm_provider(provider)


def provider_label(provider: Optional[str] = None) -> str:
    """Label manusia untuk ditampilkan di dashboard/API."""
    normalized = normalize_provider(provider)
    if normalized == PROVIDER_OPENAI_COMPAT:
        return f"openai_compat ({settings.LLM_MODEL})"
    return f"ollama ({settings.OLLAMA_MODEL})"


def llm_metadata(provider: Optional[str] = None) -> dict[str, Any]:
    """Metadata provider untuk ``eval_runs.config_json``.

    Tidak pernah memuat API key.
    """
    normalized = normalize_provider(provider)
    return {
        "provider": normalized,
        "base_url": settings.default_base_url(normalized),
        "model": settings.default_model(normalized),
    }


def create_client(provider: Optional[str] = None, **kwargs) -> LLMClient:
    """Buat klien LLM sesuai provider aktif.

    ``kwargs`` diteruskan ke konstruktor klien (mis. ``model=`` untuk uji).
    """
    if normalize_provider(provider) == PROVIDER_OPENAI_COMPAT:
        return OpenAICompatClient(**kwargs)
    return OllamaClient(**kwargs)
