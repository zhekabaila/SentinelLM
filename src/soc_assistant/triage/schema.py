from typing import Literal
from pydantic import BaseModel, Field

Verdict = Literal["true_positive", "false_positive", "uncertain"]
Severity = Literal["info", "low", "medium", "high", "critical"]
Category = Literal[
    "reconnaissance", "web_sqli", "web_xss", "web_dir_enum",
    "brute_force", "malware_c2", "policy_violation", "benign", "other",
]


class TriageOutput(BaseModel):
    verdict: Verdict
    severity: Severity
    attack_category: Category
    confidence: float = Field(ge=0.0, le=1.0)
    summary: str = Field(max_length=400)               # 1-2 kalimat
    reasoning: str = Field(max_length=800)             # alasan singkat berbasis bukti
    indicators: list[str] = Field(max_length=6)        # bukti dari data alert
    recommended_actions: list[str] = Field(max_length=4) # saran tindakan