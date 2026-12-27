"""Human-readable behavioral anomaly explanation builder for Model 2."""

from __future__ import annotations

from app.modules.artha_anomaly_detection.detector import AnomalyDetectionResult


def build_anomaly_summary(result: AnomalyDetectionResult) -> str:
    """Produce a clear, non-accusatory summary explanation for an anomaly analysis."""
    if result.status == "INSUFFICIENT_DATA":
        return (
            "Insufficient historical transaction data to establish a personal behavioral "
            "baseline. No anomaly score was assigned."
        )
    if result.status == "ANALYSIS_UNAVAILABLE":
        return (
            "Behavioral anomaly analysis could not be completed at this time. "
            "No conclusion can be drawn."
        )

    count = len(result.indicators)
    if result.status == "NORMAL":
        if count == 0:
            return (
                "Transaction aligns with the established personal behavioral baseline "
                "(anomaly index 0.00/100). This is a behavioral comparison, not a guarantee."
            )
        return (
            f"Transaction broadly aligns with personal historical patterns "
            f"(anomaly index {result.anomaly_score}/100; {count} minor observation(s))."
        )

    categories = ", ".join(sorted({ind.category for ind in result.indicators}))
    label = (
        "strong behavioral deviation"
        if result.status == "HIGHLY_ANOMALOUS"
        else "moderate behavioral deviation"
    )
    return (
        f"Detected {label} from personal historical patterns "
        f"(anomaly index {result.anomaly_score}/100 across {count} indicator(s): {categories}). "
        "This indicates unusual activity for review, not confirmed fraud."
    )
