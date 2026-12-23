# ARTHA Evidence Management Workspace Report

**Component:** `apps/web/src/app/cases/page.tsx` (`Evidence & Custody` and `Report` tabs)  
**Backend APIs:** `POST /cases/{id}/evidence/upload`, `POST /cases/{id}/evidence/reference`, `GET /cases/{id}/evidence/{evId}/download`, `GET`/`POST /cases/{id}/evidence/{evId}/custody`, `GET /cases/{id}/report`

---

## 1. Evidence & Custody Capabilities

- **Encrypted File Upload:** Uploads files via multipart `FormData` to `POST /cases/{id}/evidence/upload` (backend validates MIME, extension, magic bytes, PDF active content, `<=10 MB`, seals with `AES-256-GCM` `ARTHAENC1`, and computes `SHA-256`).
- **Platform Evidence Referencing:** Attaches existing `ARTHA_CONNECT`, `ARTHA_SENTINEL`, `ARTHA_TRACE`, or `ARTHA_ALERT` records via `POST /cases/{id}/evidence/reference`.
- **Integrity & Encryption Badges:** Displays `AES-256-GCM` vs `Reference` badge, `SHA-256` digest, and live verification status (`verified`, `corrupted_or_missing`, or `reference_only`) returned by `/cases/{id}/report`.
- **Authenticated Download:** Fetches `GET /cases/{id}/evidence/{evId}/download` with the in-memory Bearer token (`Authorization` header), triggers server-side `SHA-256` + `AES-256-GCM` verification/decryption, and saves the file locally.
- **Chain of Custody:** Loads custody history (`GET .../custody`) and allows analysts/admins to record `accessed`, `legal_hold`, `transferred`, and `released` events (`POST .../custody`).
