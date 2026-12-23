# ARTHA Three-Stage Temporal Rule Ablation (Milestone 13.3)

**Corpus:** `datasets/temporal_challenge/` (70 transactions, 13 suspicious, 57 benign)  
**Baseline F1:** Immediate `0.8182` | Evolving (`15m`) `0.9600` | Retrospective `0.9600`

---

## 1. Per-Rule Leave-One-Out Ablation Across All Three Stages

| Rule ID | Immediate F1 (Delta) | Immediate TP/FP/Sole | Evolving 15m F1 (Delta) | Evolving TP/FP/Sole | Retrospective F1 (Delta) | Retro TP/FP/Sole |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `VEL-001` | 0.7000 (`-0.1182`) | 3 / 0 / 2 | 0.7619 (`-0.1981`) | 7 / 0 / 4 | 0.8182 (`-0.1418`) | 7 / 0 / 3 |
| `VEL-002` | 0.8182 (`0.0000`) | 1 / 0 / 0 | 0.9600 (`0.0000`) | 2 / 0 / 0 | 0.9600 (`0.0000`) | 5 / 0 / 0 |
| `VAL-001` | 0.8182 (`0.0000`) | 1 / 0 / 0 | 0.9600 (`0.0000`) | 1 / 0 / 0 | 0.9600 (`0.0000`) | 1 / 0 / 0 |
| `VAL-002` | 0.5556 (`-0.2626`) | 7 / 1 / 4 | 0.8182 (`-0.1418`) | 7 / 1 / 3 | 0.8182 (`-0.1418`) | 7 / 1 / 3 |
| `CP-001` | 0.8182 (`0.0000`) | 5 / 0 / 0 | 0.9600 (`0.0000`) | 5 / 0 / 0 | 0.9600 (`0.0000`) | 5 / 0 / 0 |
| `CP-002` | 0.4706 (`-0.3476`) | 8 / 0 / 5 | 0.7000 (`-0.2600`) | 10 / 0 / 5 | 0.7000 (`-0.2600`) | 11 / 0 / 5 |
| `CP-003` | 0.8182 (`0.0000`) | 1 / 1 / 0 | 0.9600 (`0.0000`) | 1 / 1 / 0 | 0.9600 (`0.0000`) | 1 / 1 / 0 |
| `FM-001` | 0.8182 (`0.0000`) | 1 / 0 / 0 | 0.9600 (`0.0000`) | 1 / 0 / 0 | 0.9600 (`0.0000`) | 1 / 0 / 0 |
| `FM-002` | 0.8182 (`0.0000`) | 1 / 0 / 0 | 0.9600 (`0.0000`) | 1 / 0 / 0 | 0.9600 (`0.0000`) | 2 / 1 / 0 |
| `TIME-001` | 0.8182 (`0.0000`) | 3 / 0 / 0 | 0.9600 (`0.0000`) | 3 / 0 / 0 | 0.9600 (`0.0000`) | 3 / 0 / 0 |

### Analysis of `CP-002`, `VEL-001`, and `VAL-002`
- **`CP-002`** is the single highest-impact rule across all three stages (`-0.3476` Immediate, `-0.2600` Evolving/Retrospective), uniquely rescuing 5 TP transactions.
- **`VEL-001`** gains importance in Evolving (`-0.1981` F1 delta, 4 sole TPs) because it lifts burst-onset transactions once follow-on transfers arrive within 15 minutes.
- **`VAL-002`** dominates Immediate detection (`-0.2626` F1 delta, 4 sole TPs) when burst history has not yet accumulated.
