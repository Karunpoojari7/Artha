"""Alert volume breakdown (by customer, direction, category, and indicator)."""

from __future__ import annotations

from collections import Counter

from app.engine.causal_replay import ReplayItem


def compute_alert_volume_metrics(
    items: list[ReplayItem],
    *,
    unique_customers: int,
) -> dict[str, object]:
    anomalous = 0
    highly_anomalous = 0
    by_direction: Counter[str] = Counter()
    by_category: Counter[str] = Counter()
    by_indicator: Counter[str] = Counter()

    for item in items:
        st = item.output.status
        if st in {"ANOMALOUS", "HIGHLY_ANOMALOUS"}:
            if st == "ANOMALOUS":
                anomalous += 1
            else:
                highly_anomalous += 1
            by_direction[item.output.direction] += 1
            if item.output.merchant_category:
                by_category[item.output.merchant_category] += 1
            for code in item.output.indicator_codes:
                by_indicator[code] += 1

    total_flagged = anomalous + highly_anomalous
    total = len(items)
    return {
        "total_anomalous": anomalous,
        "total_highly_anomalous": highly_anomalous,
        "total_flagged": total_flagged,
        "alert_percentage": round((total_flagged / total) * 100.0, 2) if total else 0.0,
        "avg_alerts_per_customer": round(total_flagged / unique_customers, 4)
        if unique_customers
        else 0.0,
        "by_direction": dict(by_direction),
        "by_merchant_category": dict(by_category),
        "top_indicators": [
            {"indicator_code": code, "count": cnt} for code, cnt in by_indicator.most_common(15)
        ],
    }
