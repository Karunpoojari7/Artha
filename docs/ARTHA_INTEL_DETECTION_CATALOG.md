# ARTHA INTEL — Detection Pattern Catalog (`intel-feat-v1.0`)

All 12 detectors operate deterministically over authorized CONNECT transactions using integer-paise arithmetic and return explicit limitations and suggested investigative actions. None assert fraud or criminal guilt.

| Code | Category | Method | Default Thresholds |
|---|---|---|---|
| `INTEL-PAT-01` | `RAPID_PASS_THROUGH` | `deterministic_temporal_flow` | Credit -> >=75% Debit within 30 min |
| `INTEL-PAT-02` | `MULE_ACCOUNT_INDICATOR` | `deterministic_fan_in_out` | >=3 inbound sources and >=2 outbound targets |
| `INTEL-PAT-03` | `MULTI_COUNTERPARTY_HUB` | `deterministic_counterparty_cardinality` | >=4 distinct counterparties |
| `INTEL-PAT-04` | `TRANSACTION_VELOCITY` | `deterministic_sliding_window` | >=5 transactions within 60 min |
| `INTEL-PAT-05` | `CIRCULAR_FLOW` | `deterministic_bidirectional_flow` | Both DEBIT and CREDIT with same counterparty |
| `INTEL-PAT-06` | `LAYERED_TRANSFERS` | `deterministic_sequence_stepdown` | >=3 decreasing debits within 2h |
| `INTEL-PAT-07` | `STRUCTURING_INDICATOR` | `deterministic_band_clustering` | >=3 txs in INR 40,000–49,999.99 band |
| `INTEL-PAT-08` | `DORMANT_TO_ACTIVE` | `deterministic_inactivity_gap` | >=30-day inactivity gap followed by activity |
| `INTEL-PAT-09` | `UNUSUAL_TIMING` | `deterministic_ist_hour_window` | >=3 txs between 00:00 and 05:00 IST |
| `INTEL-PAT-10` | `REPEATED_BENEFICIARY` | `deterministic_frequency_aggregation` | >=3 txs with same counterparty |
| `INTEL-PAT-11` | `CROSS_ACCOUNT_COORDINATION` | `deterministic_cross_connection_sync` | Matching counterparty or amount across connections <=15 min |
| `INTEL-PAT-12` | `TRANSACTION_CONCENTRATION` | `deterministic_volume_concentration` | >=60% outbound value to single counterparty (>=3 debits) |
