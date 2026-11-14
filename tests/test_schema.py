"""Test untuk TriageOutput schema dan validasi."""
import pytest
from soc_assistant.triage.schema import TriageOutput, Verdict, Severity, Category


class TestTriageOutput:
    """Test schema TriageOutput sesuai LLM_SPEC.md."""

    def test_valid_triage_output(self):
        """Test valid TriageOutput instance."""
        data = {
            "verdict": "true_positive",
            "severity": "high",
            "attack_category": "web_sqli",
            "confidence": 0.86,
            "summary": "Terdeteksi upaya SQL injection",
            "reasoning": "Payload berisi UNION SELECT",
            "indicators": ["UNION SELECT", "HTTP 200"],
            "recommended_actions": ["Periksa log", "Blokir IP"],
        }
        result = TriageOutput.model_validate(data)
        assert result.verdict == "true_positive"
        assert result.severity == "high"
        assert result.attack_category == "web_sqli"
        assert 0.0 <= result.confidence <= 1.0
        assert len(result.summary) <= 400
        assert len(result.reasoning) <= 800
        assert len(result.indicators) <= 6
        assert len(result.recommended_actions) <= 4

    def test_false_positive_consistency(self):
        """Test aturan konsistensi: verdict=false_positive → category=benign dan severity∈{info,low}."""
        data = {
            "verdict": "false_positive",
            "severity": "info",
            "attack_category": "benign",
            "confidence": 0.9,
            "summary": "Alert normal, tidak ada ancaman",
            "reasoning": "Trafik rutin",
            "indicators": [],
            "recommended_actions": ["Tidak ada action"],
        }
        result = TriageOutput.model_validate(data)
        # Aturan logis (validasi di kode, bukan LLM):
        assert result.verdict == "false_positive"
        assert result.attack_category == "benign"
        assert result.severity in ("info", "low")

    def test_uncertain_low_confidence(self):
        """Test uncertain verdict dengan confidence rendah."""
        data = {
            "verdict": "uncertain",
            "severity": "low",
            "attack_category": "other",
            "confidence": 0.3,
            "summary": "Bukti tidak cukup",
            "reasoning": "Data alert tidak jelas",
            "indicators": ["payload terpotong"],
            "recommended_actions": ["Amati lebih lanjut"],
        }
        result = TriageOutput.model_validate(data)
        assert result.verdict == "uncertain"
        assert result.confidence == 0.3

    def test_confidence_percent_normalized(self):
        """Model lokal kadang mengembalikan 80; normalisasi ke 0.8."""
        data = {
            "verdict": "true_positive",
            "severity": "high",
            "attack_category": "web_sqli",
            "confidence": 80,
            "summary": "Test",
            "reasoning": "Test",
            "indicators": [],
            "recommended_actions": [],
        }
        assert TriageOutput.model_validate(data).confidence == 0.8
        assert (
            TriageOutput.model_validate({**data, "confidence": "85%"}).confidence
            == 0.85
        )

    def test_invalid_confidence_raises(self):
        data = {
            "verdict": "true_positive",
            "severity": "high",
            "attack_category": "web_sqli",
            "confidence": 101,
            "summary": "Test",
            "reasoning": "Test",
            "indicators": [],
            "recommended_actions": [],
        }
        with pytest.raises(Exception):
            TriageOutput.model_validate(data)

    @pytest.mark.parametrize("category", [
        "reconnaissance", "web_sqli", "web_xss", "web_dir_enum",
        "brute_force", "malware_c2", "policy_violation", "benign", "other",
    ])
    def test_all_categories(self, category):
        """Test semua kategori attack_category valid."""
        data = {
            "verdict": "true_positive",
            "severity": "high",
            "attack_category": category,
            "confidence": 1.0,
            "summary": "Test summary",
            "reasoning": "Test reasoning",
            "indicators": ["test"],
            "recommended_actions": ["action"],
        }
        result = TriageOutput.model_validate(data)
        assert result.attack_category == category

    def test_invalid_verdict_raises(self):
        """Test bahwa verdict invalid memicu ValidationError."""
        with pytest.raises(Exception):
            TriageOutput.model_validate({
                "verdict": "invalid_verdict",
                "severity": "high",
                "attack_category": "web_sqli",
                "confidence": 1.0,
                "summary": "test",
                "reasoning": "test",
                "indicators": ["test"],
                "recommended_actions": ["test"],
            })

    def test_invalid_severity_raises(self):
        """Test bahwa severity invalid memicu ValidationError."""
        with pytest.raises(Exception):
            TriageOutput.model_validate({
                "verdict": "true_positive",
                "severity": "invalid_severity",
                "attack_category": "web_sqli",
                "confidence": 1.0,
                "summary": "test",
                "reasoning": "test",
                "indicators": ["test"],
                "recommended_actions": ["test"],
            })