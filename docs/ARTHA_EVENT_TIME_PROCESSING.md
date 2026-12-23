# ARTHA Event-Time Processing & Sequencing Specification (Milestone 13.2)

**Module:** `intelligence/features.py` & `backend/app/modules/artha_sentinel/service.py`  
**Schema Version:** `feat-0.1.0`

---

## 1. Event Time vs. Ingestion Time

Financial statements and payment feeds frequently arrive out of order, in delayed batches, or across timezones. ARTHA SENTINEL strictly distinguishes:
- **Event time (`occurred_at`):** When the financial transaction actually occurred.
- **Ingestion time (`created_at`):** When the record was written into ARTHA CONNECT.

All temporal windows (`15m`, `1h`, `24h`, `7d`, `30m`) and historical baselines are computed strictly on **event time (`occurred_at`)**, never ingestion order.

---

## 2. Deterministic Ordering & Tie-Breaking Policy

1. **Timezone Normalization (`_as_utc`):**
   - Aware datetimes are normalized to UTC (`dt.astimezone(UTC)`).
   - Naive datetimes are interpreted as UTC (`dt.replace(tzinfo=UTC)`) and flagged in `data_quality_notes` when needed.
   - IST hour-of-day (`hour_of_day_ist`) is computed by converting the UTC-normalized timestamp using the fixed `+05:30` IST offset.
2. **Equal Timestamps:**
   - When multiple transactions share the exact same `occurred_at`, `prior` includes peers with `occurred_at <= target_ts` and `id != target.id`, sorted deterministically by `(occurred_at_utc, str(id))`.
   - This guarantees identical feature vectors regardless of database row return order or CSV ingestion order.
3. **Out-of-Order & Delayed Ingestion:**
   - If a transaction at $t_1$ is ingested before an earlier transaction at $t_0 < t_1$, an immediate assessment at $t_1$ sees only what was ingested at that time; once $t_0$ arrives, a Stage B (`evolving`) or Stage C (`retrospective`) assessment re-evaluates using full event-time ordering `(occurred_at_utc, str(id))`.
4. **Duplicate Transactions:**
   - CONNECT deduplication prevents duplicate ingestion of identical transactions; in `compute_transaction_features`, `h.id != target.id` guarantees the target never enters its own historical baseline.
5. **Missing / Invalid Timestamps:**
   - Transactions with missing or unparseable timestamps are rejected at CONNECT ingestion; defensive guards in temporal helpers handle naive timestamps cleanly without raising `TypeError`.

---

## 3. Window Boundary Semantics

For a target transaction at $t$:
- `15m` window: $[t - 15\text{m}, t]$ (inclusive)
- `1h` window: $[t - 1\text{h}, t]$ (inclusive)
- `30m` pass-through window: $[t - 30\text{m}, t]$ (inclusive)
- `24h` window: $[t - 24\text{h}, t]$ (inclusive)
- `7d` window: $[t - 7\text{d}, t]$ (inclusive)

For **evolving** and **retrospective** assessments with `evaluation_as_of` $= t_{\text{eval}} > t$:
- Forward burst window: $(t, \min(t_{\text{eval}}, t + 15\text{m})]$ for `VEL-001`, $(t, \min(t_{\text{eval}}, t + 1\text{h})]$ for `VEL-002`, $(t, \min(t_{\text{eval}}, t + 24\text{h})]$ for `CP-002`/`FM-002`.
- Causal prefix baseline (`median_amount_minor`, `has_sufficient_history`, `new_counterparty_flag` at $t$) remains anchored to $t$ so future transactions do not contaminate the account's prior baseline.
