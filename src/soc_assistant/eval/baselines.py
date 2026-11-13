"""Baselines module - Baseline models untuk perbandingan."""

from sklearn.dummy import DummyClassifier


def baseline_majority(y_true):
    """
    Baseline B0: Selalu prediksi kelas terbanyak di split dev.
    
    Args:
        y_true: List of ground truth labels (0/1 untuk binary, atau string severity)
    
    Returns:
        List of predictions (semua kelas terbanyak)
    """
    if not y_true:
        return []
    
    # Jika binary (0/1), prediksi mayoritas
    if all(isinstance(x, (int, float)) and x in [0, 1] for x in y_true):
        majority = 1 if sum(y_true) >= len(y_true) / 2 else 0
        return [majority] * len(y_true)
    
    # Jika severity string, prediksi kelas terbanyak
    from collections import Counter
    counter = Counter(y_true)
    majority_class = counter.most_common(1)[0][0]
    return [majority_class] * len(y_true)


def baseline_suricata_severity(y_true_severity, source_severity_map={1: "high", 2: "medium", 3: "low"}):
    """
    Baseline B1: Peta source_severity ke severity prediksi.
    
    Args:
        y_true_severity: List of ground truth severity strings
        source_severity_map: Peta dari source_severity integer ke severity string
    
    Returns:
        List of predicted severity strings
    """
    return [source_severity_map.get(s, "info") for s in y_true_severity]


def baseline_category_rule(y_true_category, category_severity_map):
    """
    Baseline B2: Peta category Suricata ke severity dengan tabel statis.
    
    Args:
        y_true_category: List of category strings
        category_severity_map: Peta dari category ke severity
    
    Returns:
        List of predicted severity strings
    """
    return [category_severity_map.get(c, "info") for c in y_true_category]
