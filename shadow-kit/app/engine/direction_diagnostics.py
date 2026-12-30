"""Isolated debit/credit direction-split diagnostics (supporting analysis only).

Strictly separated from production Model 2 scoring; never modifies anomaly classifications.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.ingestion.mapper import CanonicalShadowTransaction


def _int_median(sorted_vals: list[int]) -> int:
    n = len(sorted_vals)
    if n == 0:
        return 0
    mid = n // 2
    return sorted_vals[mid] if n % 2 == 1 else (sorted_vals[mid - 1] + sorted_vals[mid]) // 2


def _int_p90(sorted_vals: list[int]) -> int:
    if not sorted_vals:
        return 0
    idx = min(len(sorted_vals) - 1, max(0, round((len(sorted_vals) - 1) * 0.90)))
    return sorted_vals[idx]


@dataclass(frozen=True)
class DirectionDiagnosticsSummary:
    debit_count: int
    credit_count: int
    debit_median_minor: int
    credit_median_minor: int
    debit_p90_minor: int
    credit_p90_minor: int
    missing_directions: list[str]
    diagnostic_note: str


def compute_direction_diagnostics(
    transactions: list[CanonicalShadowTransaction],
) -> DirectionDiagnosticsSummary:
    debits = sorted(tx.amount_minor for tx in transactions if tx.direction == "DEBIT")
    credits = sorted(tx.amount_minor for tx in transactions if tx.direction == "CREDIT")

    missing: list[str] = []
    if not debits:
        missing.append("DEBIT")
    if not credits:
        missing.append("CREDIT")

    return DirectionDiagnosticsSummary(
        debit_count=len(debits),
        credit_count=len(credits),
        debit_median_minor=_int_median(debits),
        credit_median_minor=_int_median(credits),
        debit_p90_minor=_int_p90(debits),
        credit_p90_minor=_int_p90(credits),
        missing_directions=missing,
        diagnostic_note=(
            "Supporting direction-split distribution analysis only (not independent fraud "
            "conclusions and does not alter production m2-1.0.0 scoring)."
        ),
    )
