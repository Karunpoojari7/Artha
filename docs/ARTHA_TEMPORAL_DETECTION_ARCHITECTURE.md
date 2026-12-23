# ARTHA Temporal Detection Architecture (Milestone 13.2)

**Status:** Approved for Milestone 13.2  
**Module:** ARTHA SENTINEL (`backend/app/modules/artha_sentinel/`, `intelligence/`)  
**Baseline Preserved:** `RULE_SET_VERSION = "rules-0.1.0"`, `FEATURE_SCHEMA_VERSION = "feat-0.1.0"`, threshold `35.00`, holdout baseline `TP=118, FP=0, TN=155, FN=2, Precision=1.000, Recall=0.983, F1=0.992`.

---

## 1. Problem Statement: The First-Transaction Burst Limitation

In Milestone 13.1, two holdout false negatives occurred on the **first transaction of a suspicious burst**:
- At transaction time $t_0$, only prior history ($t \le t_0$) is causally observable.
- When a transaction at $t_0$ is a ₹15,000 debit to a new counterparty (`CP-001`: +15.00) and deviates from personal baseline (`VAL-002` or similar: +15.00–20.00), its **immediate** `heuristic_index` is `30.00`, below the `35.00` alert threshold.
- Moments later ($t_1, t_2 \in [t_0, t_0 + 15\text{m}]$), rapid follow-on debits arrive (`VEL-001`, `CP-002`, `FM-001`), pushing subsequent transactions well above `35.00`.

Attempting to "fix" this by lowering the global immediate threshold or peeking at future transactions during immediate scoring would either inflate false positives on benign first-time transfers or violate causal integrity. Instead, ARTHA separates detection into **three distinct, non-destructive temporal stages**.

---

## 2. Three-Stage Temporal Detection Model

### Stage A — Immediate Transaction Assessment (`assessment_stage = "immediate"`)
- **Purpose:** Real-time / ingestion-time causal triage.
- **Data Boundary:** Strict causal window $t \le t_{\text{target}}$ (excluding `target.id` from `prior`). Never uses future transactions.
- **API:** `POST /v1/risk/assess` (default stage `"immediate"`).
- **Guarantee:** Reproducible from the transaction's causal prefix at occurrence time.

### Stage B — Evolving Behavioural Assessment (`assessment_stage = "evolving"`)
- **Purpose:** Re-evaluate an earlier transaction as subsequent activity arrives within a bounded forward observation window $[t_{\text{target}}, t_{\text{as\_of}}]$ (e.g., 15m, 1h, 24h).
- **Signals:** Captures whether $t_{\text{target}}$ became the **onset** of a 15-minute velocity burst (`VEL-001`), 1-hour spike (`VEL-002`), repeated new-counterparty structuring (`CP-002`), or 24-hour drain (`FM-002`).
- **Non-Destructive Rule:** Creates a **new** `RiskAssessment` record tagged `assessment_stage="evolving"` and linked via `parent_assessment_id` in `features_snapshot`. The original `immediate` `RiskAssessment` and its `assessed_at` timestamp are **never overwritten**.
- **API:** `POST /v1/risk/assess/evolving` (or `stage="evolving"` with `evaluation_as_of`).

### Stage C — Retrospective Investigation Assessment (`assessment_stage = "retrospective"`)
- **Purpose:** Investigator-triggered historical re-evaluation of a transaction or account window using all currently ingested events up to `evaluation_as_of` (or all available account history when `evaluation_as_of` is omitted).
- **Labelling & Audit:** Explicitly tagged `assessment_stage="retrospective"`, `is_retrospective=True`, preserving the original immediate assessment ID and timestamp, plus an audit event `sentinel.retrospective_assessed`.
- **API:** `POST /v1/risk/assess/retrospective`.

---

## 3. Non-Destructive Persistence & API Compatibility

- Existing `RiskAssessment` rows remain immutable append-only records in `risk_assessments`.
- `features_snapshot` stores `temporal_context`:
  - `assessment_stage`: `"immediate"` | `"evolving"` | `"retrospective"`
  - `evaluation_as_of`: ISO-8601 UTC timestamp
  - `parent_assessment_id`: UUID string of original immediate assessment (if one exists)
  - `burst_onset_detected`: boolean indicating whether subsequent window activity elevated an earlier transaction
  - `explanation_details`: structured analyst explanation object (what, when, rules, contributing transaction IDs, why suspicious, stage, recommended evidence).
- `RiskAssessmentResponse` exposes `assessment_stage` (default `"immediate"`), `is_retrospective` (default `False`), and `explanation_details` (optional) without breaking any existing Milestone 1–13.1 client or schema contract.
- `score_type` remains `"heuristic_index"` across all stages — never a fraud probability.
