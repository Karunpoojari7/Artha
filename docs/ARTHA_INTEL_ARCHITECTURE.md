# ARTHA INTEL Architecture (Milestone 14)

**Module:** `backend/app/modules/artha_intel/` (`router.py`, `service.py`, `context_service.py`, `provider.py`, `schemas.py`)  
**Migration:** `0009_artha_intel_context.py` (extending `0008_artha_intel.py`)

---

## 1. Purpose & Non-Redundancy

ARTHA INTEL enriches existing ARTHA investigations with contextual intelligence without replacing or duplicating GUARD, CONNECT, SENTINEL, TRACE, ALERT, or RESPONSE:
- **Existing Pattern & Network Layer (`0008`):** `IntelAnalysis`, `IntelFinding`, `IntelCorrelation`, `IntelRecommendation`, `IntelReviewEvent`.
- **New Context & Infrastructure Layer (`0009`):** `IntelIndicator`, `IntelContextRelationship`, `IntelIndicatorEvent`, plus `IntelProviderAdapter` (`SyntheticInfrastructureIntelProvider`).
- **Epistemic Boundary:** Intelligence indicators provide investigative context only and never establish criminal activity or automatically alter SENTINEL scores or ALERT states.
