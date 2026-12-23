# ARTHA ALERT — Notification Design

- **Active Channel:** `in_app` (`notifications` table) via `InAppNotificationProvider`.
- **Supported Events:** `alert_created`, `alert_assigned`, `alert_reassigned`, `alert_escalated`, `alert_status_changed`, `new_comment`.
- **Limitations:** No external email, SMS, or push provider is integrated in Milestone 5. `delivery_status="delivered"` reflects in-app persistence only and does not prove an analyst or customer read the alert.
- **Privacy:** Notifications exclude raw account numbers, PINs, OTPs, and full transaction payloads.
