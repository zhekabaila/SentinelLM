from typing import Literal

from pydantic import BaseModel, Field, field_validator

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

    @field_validator("confidence", mode="before")
    @classmethod
    def normalize_confidence(cls, value):
        """Terima confidence 0..1 atau persen 0..100 dari model.

        Sebagian model lokal mengembalikan ``80`` alih-alih ``0.8``. Nilai
        persen dinormalisasi ke 0..1 agar keluaran tetap tervalidasi tanpa
        membuang hasil yang sebenarnya valid.
        """
        if isinstance(value, str):
            text = value.strip().rstrip("%")
            try:
                value = float(text)
            except ValueError as exc:
                raise ValueError("confidence harus berupa angka") from exc
        if not isinstance(value, (int, float)):
            raise ValueError("confidence harus berupa angka")
        if 1 < value <= 100:
            value = value / 100
        if value < 0 or value > 1:
            raise ValueError("confidence harus berada pada 0..1 atau 0..100")
        return float(value)
