"""Pemuatan, sanitasi, dan rendering prompt triase."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Optional

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from soc_assistant.config import PROJECT_ROOT, settings

PROMPTS_DIR = PROJECT_ROOT / "prompts"

_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_CLOSE_TAG = re.compile(r"</\s*alert_data\s*>", re.IGNORECASE)
_OPEN_TAG = re.compile(r"<\s*alert_data\s*>", re.IGNORECASE)


class PromptNotFoundError(FileNotFoundError):
    pass


def sanitize_text(value: Any, max_chars: Optional[int] = None, *, single_line: bool = False) -> str:
    """Hapus karakter kontrol, netralkan tag data, dan potong panjang teks."""
    if value is None:
        return ""
    text = str(value)
    text = _CONTROL_CHARS.sub("", text)
    text = _CLOSE_TAG.sub("</alert_data_>", text)
    text = _OPEN_TAG.sub("<alert_data_>", text)
    if max_chars is not None:
        text = text[: int(max_chars)]
    if single_line:
        text = text.replace("\r", " ").replace("\n", " ").replace("\t", " ")
    return text


def load_system_prompt(
    version: Optional[str] = None, output_language: Optional[str] = None
) -> str:
    """Muat system prompt dari ``prompts/triage_<version>.system.txt``."""
    version = version or settings.PROMPT_VERSION
    path = PROMPTS_DIR / f"triage_{version}.system.txt"
    if not path.exists():
        raise PromptNotFoundError(f"System prompt tidak ditemukan: {path}")
    language = output_language or settings.OUTPUT_LANGUAGE
    return path.read_text(encoding="utf-8").replace("{output_language}", language)


def _jinja_env() -> Environment:
    return Environment(
        loader=FileSystemLoader(str(PROMPTS_DIR)),
        undefined=StrictUndefined,
        autoescape=False,
        keep_trailing_newline=True,
    )


def render_user_prompt(
    context: dict[str, Any],
    version: Optional[str] = None,
    *,
    max_chars: Optional[int] = None,
) -> str:
    """Render user prompt dari konteks yang sudah disanitasi."""
    version = version or settings.PROMPT_VERSION
    template_name = f"triage_{version}.user.jinja"
    if not (PROMPTS_DIR / template_name).exists():
        raise PromptNotFoundError(f"User prompt tidak ditemukan: {template_name}")

    limit = int(settings.PAYLOAD_MAX_CHARS if max_chars is None else max_chars)
    enrichment = "on" if context.get("enrichment", "on") == "on" else "off"

    values = {
        "enrichment": enrichment,
        "signature": sanitize_text(context.get("signature"), 300, single_line=True),
        "signature_id": context.get("signature_id", 0) or 0,
        "category": sanitize_text(context.get("category"), 120, single_line=True),
        "source_severity": (
            context.get("source_severity")
            if context.get("source_severity") is not None
            else "tidak tersedia"
        ),
        "alert_count": int(context.get("alert_count", 0) or 0),
        "duration_seconds": context.get("duration_seconds", 0) or 0,
        "src_ip": sanitize_text(context.get("src_ip"), 64, single_line=True),
        "dst_ip": sanitize_text(context.get("dst_ip"), 64, single_line=True),
        "dst_ports": context.get("dst_ports") or [],
        "http_method": sanitize_text(context.get("http_method"), 16, single_line=True),
        "http_url": sanitize_text(context.get("http_url"), 500, single_line=True),
        "http_status": context.get("http_status"),
        "user_agent": sanitize_text(context.get("user_agent"), 300, single_line=True),
        "payload_excerpt": sanitize_text(
            context.get("payload_excerpt"), limit, single_line=True
        ),
        # Field enrichment hanya diisi ketika mode on.
        "src_role": sanitize_text(context.get("src_role"), 120, single_line=True),
        "dst_role": sanitize_text(context.get("dst_role"), 120, single_line=True),
        "dst_criticality": sanitize_text(
            context.get("dst_criticality"), 40, single_line=True
        ),
        "dst_service": sanitize_text(
            context.get("dst_service"), 120, single_line=True
        ),
        "related_signatures": [
            sanitize_text(item, 200, single_line=True)
            for item in (context.get("related_signatures") or [])
        ],
    }
    return _jinja_env().get_template(template_name).render(**values)
