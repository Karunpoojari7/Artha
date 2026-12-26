export interface ScamIndicator {
  code: string;
  category: string;
  severity: string;
  title: string;
  evidence: string;
  weight: number;
  rule_version?: string;
}

export interface RecommendedAction {
  priority: number;
  action_code: string;
  label: string;
  details: string;
}

export interface ScamScanResult {
  scan_id: string;
  scan_type: "url" | "message" | "combined";
  created_at: string;
  normalized_url?: {
    scheme: string;
    ascii_host: string;
    unicode_host: string;
    registrable_domain?: string | null;
    subdomain?: string | null;
    is_idn: boolean;
    path_redacted: string;
    url_fingerprint: string;
  } | null;
  redacted_preview?: string | null;
  detected_language?: string | null;
  language_supported?: boolean;
  risk_score: number;
  risk_level: "low" | "medium" | "high" | "critical" | "inconclusive";
  classification?: "MALICIOUS" | "SUSPICIOUS" | "NO_KNOWN_THREATS_DETECTED" | "INCONCLUSIVE";
  analysis_status?: string;
  confidence: number;
  uncertainty_state: string;
  uncertainty_statement?: string;
  scam_category: string;
  reason_codes?: string[];
  indicators: ScamIndicator[];
  extracted_observables: {
    indicator_type: string;
    masked_value: string;
    fingerprint: string;
  }[];
  embedded_urls?: {
    ascii_host: string;
    registrable_domain?: string | null;
    risk_score: number;
    risk_level: string;
  }[];
  threat_intel_summary: {
    checked: boolean;
    status: string;
    matches: number;
    provider_ids: string[];
    is_synthetic: boolean;
    cache_hit?: boolean;
    freshness_seconds?: number;
  };
  summary_explanation: string;
  recommended_actions: RecommendedAction[];
  model_info: {
    engine_version: string;
    ruleset_version: string;
    url_model_version?: string | null;
    message_model_version?: string | null;
    ml_status: string;
  };
}

export interface ScamHistoryItem {
  scan_id: string;
  scan_type: string;
  normalized_host?: string | null;
  redacted_preview?: string | null;
  risk_score: number;
  risk_level: string;
  confidence: number;
  uncertainty_state: string;
  scam_category: string;
  created_at: string;
}

export type CheckerTab = "url" | "message" | "email";
