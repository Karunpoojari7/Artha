# ARTHA TRACE — Entity Resolution

## 1. Supported Entity Types
- `account` (`confirmed`, confidence `1.00`): Tokenized bank account from an authorized connection.
- `counterparty` (`inferred`, confidence `0.75` or `0.30` if generic): Normalized counterparty/VPA identifier.
- `merchant` (`inferred`, confidence `0.75` or `0.30` if generic): Normalized merchant name.

## 2. Normalization & Non-Merging Policy
- `normalize_identifier` trims/lowercases/collapses whitespace and masks long numeric sequences (`****1234`).
- Distinct identifiers with similar names (e.g., `rahul@okaxis` vs. `rahul_kumar@okaxis`) are **never** fuzzy-merged.
- Generic/public identifiers (`upi`, `atm`, `pos`, `cash`, `unknown`, `self`) receive confidence `0.30` and are explicitly marked as non-identifying.
