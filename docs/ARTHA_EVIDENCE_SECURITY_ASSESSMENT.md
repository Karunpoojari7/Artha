# ARTHA Evidence & Chain-of-Custody Security Assessment (Milestone 18)

- **Upload Controls (`evidence_store.py`):** Streaming file-size caps, MIME/extension/magic-byte checks, `Path(...).name` filename sanitization, server-generated storage filenames, symlink/traversal rejection, and atomic storage cleanup on DB rollback.
- **Integrity & Confidentiality (`evidence_crypto.py`):** `SHA-256` digest verified against stored bytes; `AES-256-GCM` (`ARTHAENC1`) envelope encryption at rest.
- **Chain of Custody:** Application-level append-only `EvidenceCustodyEvent` log, custodian transfer validation, and RBAC download controls.
- **Honest Limitation:** Application-level append-only tables do **not** constitute hardware/cloud WORM storage or legal forensic admissibility certification; privileged DBAs could alter DB rows unless external WORM/signing is added.
