# ARTHA Model 1 — Adversarial & Security Test Report

**Date:** 2026-12-26  
**Target:** Live Docker Backend (`http://127.0.0.1:8001/v1/scam-analysis/*`)

---

## 1. Live Adversarial Cases Executed

| Case | Classification | Risk Level & Score | Language / Status | Key Evidence / Behavior |
|---|---|---|---|---|
| Obfuscated userinfo + IP + port + double encoding + `?otp=` | `MALICIOUS` | `critical` (`75`) | `en` / `completed` | `USERINFO_AUTHORITY_CONFUSION`, `CREDENTIAL_QUERY_PARAMETERS`, `IP_LITERAL_HOST`, `SUSPICIOUS_URL_ENCODING`, `UNUSUAL_PORT` |
| Punycode IDN brand lookalike (`xn--sbi-kyc-09a.example`) | `MALICIOUS` | `critical` (`75`) | `en` / `completed` | `BRAND_IMPERSONATION_DOMAIN`, `PUNYCODE_IDN_DOMAIN`, `SENSITIVE_LURE_KEYWORDS` |
| Redirect manipulation (`?redirect=https://evil-phish.top/steal`) | `SUSPICIOUS` | `medium` (`32`) | `en` / `completed` | `REDIRECT_PARAM_MANIPULATION` |
| URL shortener (`https://bit.ly/urgent-kyc-update`) | `SUSPICIOUS` | `medium` (`43`) | `en` / `completed` | `URL_SHORTENER_OBFUSCATION`, `SENSITIVE_LURE_KEYWORDS` |
| Unknown benign domain (`https://www.example-bakery.com/menu`) | `NO_KNOWN_THREATS_DETECTED` | `low` (`12`) | `en` / `completed` | Not falsely flagged as malicious |
| Internal SSRF target (`http://127.0.0.1:8001/v1/health`) | `MALICIOUS` | `high` (`52`) | `en` / `completed` | Analysed offline; never fetched from server |
| Misspelled scam (`Urgnt k.y.c suspendd!! Verfiy o.t.p now`) | `MALICIOUS` | `critical` (`76`) | `en` (`supported=true`) | Regex & ML baseline caught obfuscated lure |
| Mixed-language (`Your account is blocked कृपया OTP share करें`) | `INCONCLUSIVE` | `inconclusive` (`0`) | `mixed` (`supported=false`) | Explicitly marked unsupported |
| Legitimate bank OTP (`Do not share OTP with anyone`) | `NO_KNOWN_THREATS_DETECTED` | `low` (`11`) | `en` (`supported=true`) | Defensive phrasing suppressed `OTP_PIN_SOLICITATION` |
| Legitimate delivery (`Your parcel has been dispatched...`) | `NO_KNOWN_THREATS_DETECTED` | `low` (`12`) | `en` (`supported=true`) | No false positive |
| Oversized URL (`>2048` chars) | Rejected | `HTTP 422` | `VALIDATION_ERROR` | Input length limit enforced |
