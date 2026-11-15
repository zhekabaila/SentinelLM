"""SOC Assistant LLM Module - Ollama/cloud client, provider factory, structured output."""

from soc_assistant.llm.factory import (  # noqa: F401
    LLMClient,
    create_client,
    normalize_provider,
    provider_label,
)
