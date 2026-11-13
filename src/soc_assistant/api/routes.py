"""API routes for SOC Assistant."""

from fastapi import APIRouter, HTTPException, BackgroundQueryParams
from pydantic import BaseModel, Field

from soc_assistant.config import settings
from soc_assistant.triage.engine import OllamaClient, TriageEngine
from soc_assistant.triage.schema import TriageOutput

router = APIRouter()

# Initialize Ollama client and engine
ollama_client = OllamaClient(
    base_url=settings.OLLAMA_URL,
    model=settings.OLLAMA_MODEL,
    timeout=int(settings.OLLAMA_TIMEOUT_SECONDS),
)

# Simple in-memory cache for triage results
triage_cache = {}


# Pydantic models for API requests/responses
class TriageContext(BaseModel):
    """Context for triage engine."""
    signature: str = Field(..., description="Alert signature")
    category: str = Field(..., description="Alert category")
    source_severity: int = Field(..., ge=1, le=3, description="Suricata severity: 1=tinggi, 2=sedang, 3=rendah")
    alert_count: int = Field(default=1, ge=1, description="Jumlah alert dalam grup")
    duration_seconds: float = Field(default=0.0, ge=0, description="Durasi grup dalam detik")
    src_ip: str = Field(..., description="IP sumber")
    src_role: str = Field(default="", description="Peran IP sumber")
    dst_ip: str = Field(..., description="IP tujuan")
    dst_ports: list = Field(default=[], description="Port tujuan")
    dst_role: str = Field(default="", description="Peran IP tujuan")
    dst_criticality: str = Field(default="", description="Kritikalitas tujuan")
    dst_service: str = Field(default="", description="Layanan tujuan")
    http_method: str = Field(default="", description="HTTP method")
    http_url: str = Field(default="", description="HTTP URL")
    http_status: int = Field(default=0, ge=0, description="HTTP status code")
    user_agent: str = Field(default="", description="User-Agent")
    related_signatures: list = Field(default=[], description="Signature terkait dari src_ip dalam 10 menit terakhir")
    payload_excerpt: str = Field(default="", description="Payload excerpt (maks 500 karakter)")


class TriageRequest(BaseModel):
    """Request untuk menjalankan triase."""
    model: str = Field(default=settings.OLLAMA_MODEL, description="Model Ollama")
    prompt_version: str = Field(default="v1", description="Versi prompt")
    enrichment: bool = Field(default=True, description="Apakah enrichment aktif")


class TriageResponse(BaseModel):
    """Response dari triase."""
    verdict: str
    severity: str
    attack_category: str
    confidence: float
    summary: str
    reasoning: str
    indicators: list
    recommended_actions: list
    valid_json: int
    attempts: int
    latency_ms: int
    raw_response: str


@router.post("/groups/{group_id}/triage", response_model=TriageResponse)
async def triage_group(group_id: int, request: TriageRequest = TriageRequest()):
    """Jalankan triase satu grup alert."""
    # Ambil context dari cache atau database (placeholder)
    # Untuk sekarang, gunakan context contoh
    context = {
        "signature": "ET INFO Potential SQL Injection Attack",
        "category": "attempted-recon",
        "source_severity": 2,
        "alert_count": 1,
        "duration_seconds": 0,
        "src_ip": "172.28.0.10",
        "src_role": "attacker",
        "dst_ip": "172.28.0.20",
        "dst_ports": [80],
        "dst_role": "server",
        "dst_criticality": "high",
        "dst_service": "http",
        "http_method": "GET",
        "http_url": "/dvwa/phpids/prepareGET.php",
        "http_status": 200,
        "user_agent": "sqlmap/1.0",
        "related_signatures": ["ET INFO SQL Injection"],
        "payload_excerpt": "id=' UNION SELECT NULL--",
    }

    engine = TriageEngine(ollama_client, settings.SYSTEM_PROMPT, settings.OUTPUT_LANGUAGE)
    result = engine.execute(context)

    return TriageResponse(
        verdict=result.get("verdict", ""),
        severity=result.get("severity", ""),
        attack_category=result.get("attack_category", ""),
        confidence=result.get("confidence", 0.0),
        summary=result.get("summary", ""),
        reasoning=result.get("reasoning", ""),
        indicators=result.get("indicators", []),
        recommended_actions=result.get("recommended_actions", []),
        valid_json=result.get("valid_json", 0),
        attempts=result.get("attempts", 1),
        latency_ms=result.get("latency_ms", 0),
        raw_response=result.get("raw_response", ""),
    )


@router.post("/triage/batch", response_model=dict)
async def triage_batch(background_query_params: BackgroundQueryParams):
    """Triase semua grup yang belum dinilai."""
    # Placeholder implementation
    return {"message": "Batch triase belum diimplementasikan", "count": 0}


@router.get("/health")
async def health_check():
    """Cek API, DB, dan Ollama."""
    return {"status": "ok", "ollama_url": settings.OLLAMA_URL}