# ARTHA Web Analyst Console — User Guide

## 1. Signing In
1. Navigate to `/login`.
2. Enter your ARTHA GUARD email or phone identifier and password.
3. Sessions are stored in browser memory only. Refreshing the tab clears the session and prompts re-authentication.

## 2. Workspaces
- **Executive Overview (`/`)**: Displays live alert counts, open investigations, alert severity distribution, case lifecycle distribution, recent cases, and recent SENTINEL advisory signals.
- **Alerts (`/alerts`)**: Search and filter alerts by severity (`CRITICAL`, `HIGH`, `MEDIUM`, `LOW`) or status (`NEW`, `ACKNOWLEDGED`, `IN_REVIEW`, `ESCALATED`, `RESOLVED`, `DISMISSED`). Inspect source references, acknowledge or transition status, escalate, assign (analyst/admin), and post investigation comments or internal notes.
- **Investigations (`/cases`)**: Open new investigation cases, link originating alerts, transition case status, upload evidence files (SHA-256 hashed with custody tracking), record investigator observations, add internal notes, review the chronological timeline, and generate a structured case report.
- **Transactions (`/transactions`)**: Search normalized transactions formatted in INR from integer paise (`amount_minor`), filter by `DEBIT`/`CREDIT`, inspect counterparty/UPI details, and trigger a SENTINEL risk assessment.
- **TRACE Graph (`/trace`)**: Build/refresh the authorized relationship graph, inspect confirmed vs. inferred nodes and edges, and run bounded forward or backward money-trail traces. Graph links are investigative leads, not proof of criminal activity.
- **SENTINEL Risk (`/sentinel`)**: Inspect risk assessments, rule findings, and engine/model versions. Heuristic scores are advisory indicators, never calibrated fraud probabilities. Analysts and admins can train and activate synthetic baseline Isolation Forest models.
- **CONNECT Data (`/connect`)**: Create synthetic/demo connections, grant or revoke `ingest` consents, preview and confirm CSV statement imports, and generate synthetic Indian UPI/banking datasets.
