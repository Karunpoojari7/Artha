# ARTHA TRACE — Money-Trail Analysis

## 1. Bounded Multi-Hop Tracing
- **Forward (`POST /v1/trace/forward`):** Traverses outgoing edges (`t_i.occurred_at <= t_{i+1}.occurred_at`) from a starting entity.
- **Backward (`POST /v1/trace/backward`):** Traverses incoming edges (`t_i.occurred_at >= t_{i+1}.occurred_at`) into a destination entity.
- **Hard Bounds:** `1 <= max_hops <= 5`, `1 <= max_paths <= 50`.
- **Filters:** `from_ts`, `to_ts`, `min_amount_minor`, `max_amount_minor`, `exclude_types`.

## 2. Limitations
- Paths represent observed chronological transaction sequences across authorized sources; they do **not** prove physical continuity of the same funds.
- Missing or disconnected sources create visibility gaps.
