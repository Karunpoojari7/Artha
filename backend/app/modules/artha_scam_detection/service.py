"""Orchestration service, persistence, ownership enforcement, and audit logging for Model 1."""

from __future__ import annotations

import hashlib
import logging
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import status
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ArthaError
from app.models import ScamModelVersion, ScamScan, ScamScanFeedback, ScamScanIndicator, User
from app.modules.artha_guard.audit import record_audit_event
from app.modules.artha_guard.dependencies import enforce_ownership
from app.modules.artha_scam_detection.explainer import (
    build_explanation_and_actions,
    build_uncertainty_statement,
)
from app.modules.artha_scam_detection.indicator_extractor import extract_indicators
from app.modules.artha_scam_detection.message_analyzer import (
    analyze_message_text,
    redact_sensitive_message_text,
)
from app.modules.artha_scam_detection.ml_classifier import (
    MESSAGE_MODEL_VERSION,
    URL_MODEL_VERSION,
    score_message_ml,
    score_url_ml,
)
from app.modules.artha_scam_detection.risk_aggregator import (
    EvidenceItem,
    aggregate_risk,
    derive_classification,
)
from app.modules.artha_scam_detection.schemas import (
    EmbeddedUrlSummaryResponse,
    ExtractedObservableResponse,
    FeedbackCreateRequest,
    FeedbackResponse,
    IndicatorResponse,
    ModelInfoResponse,
    NormalizedUrlResponse,
    RecommendedActionResponse,
    ScamScanHistoryItem,
    ScamScanHistoryResponse,
    ScamScanResponse,
    ThreatIntelResponse,
)
from app.modules.artha_scam_detection.threat_intel_adapter import check_url_threat_intel
from app.modules.artha_scam_detection.url_lexical import analyze_url_lexical
from app.modules.artha_scam_detection.url_normalizer import normalize_url

ENGINE_VERSION = "m1-1.0.0"
RULESET_VERSION = "m1-rules-2026.12"
logger = logging.getLogger("artha.scam_detection")


def _ensure_active_model_version(
    db: Session,
    *,
    url_model_version: str | None,
    msg_model_version: str | None,
) -> None:
    existing = db.execute(
        select(ScamModelVersion).where(
            ScamModelVersion.engine_version == ENGINE_VERSION,
            ScamModelVersion.ruleset_version == RULESET_VERSION,
        )
    ).scalar_one_or_none()
    if existing is None:
        db.add(
            ScamModelVersion(
                engine_version=ENGINE_VERSION,
                ruleset_version=RULESET_VERSION,
                url_model_version=url_model_version,
                message_model_version=msg_model_version,
                status="active",
            )
        )


def _persist_and_build_response(
    db: Session,
    *,
    user: User,
    scan_type: str,
    input_fingerprint: str,
    normalized_host: str | None,
    redacted_preview: str | None,
    channel: str | None,
    norm_url_resp: NormalizedUrlResponse | None,
    evidence_items: list[EvidenceItem],
    extracted_obs: list[ExtractedObservableResponse],
    threat_intel_resp: ThreatIntelResponse,
    ml_prob: float | None,
    ml_status: str,
    url_model_version: str | None,
    msg_model_version: str | None,
    scam_category: str,
    input_length: int,
    url_features: dict[str, float] | None = None,
    detected_language: str | None = None,
    language_supported: bool = True,
    embedded_urls: list[EmbeddedUrlSummaryResponse] | None = None,
) -> ScamScanResponse:
    if not language_supported:
        assessment = aggregate_risk(
            evidence_items=[],
            ml_probability=None,
            threat_intel_matches=0,
            threat_intel_status="skipped",
            scam_category="unsupported_language",
            input_length=0,
        )
        summary = (
            f"Unsupported message language ('{detected_language}'). "
            "Stage 04 evaluates English messages only; verify independently before taking action."
        )
        uncertainty_statement = (
            "Language-specific models for Kannada/Hindi are not yet enabled; "
            "no scam classification was performed."
        )
        actions_payload = [
            {
                "priority": 1,
                "action_code": "EXERCISE_CAUTION",
                "label": "Verify through official channels",
                "details": "Language-specific models for Kannada/Hindi are not yet enabled.",
            }
        ]
        analysis_status = "unsupported_language"
    else:
        assessment = aggregate_risk(
            evidence_items=evidence_items,
            ml_probability=ml_prob,
            threat_intel_matches=threat_intel_resp.matches,
            threat_intel_status=threat_intel_resp.status,
            scam_category=scam_category,
            input_length=input_length,
        )
        summary, actions, uncertainty_statement = build_explanation_and_actions(
            assessment=assessment,
            evidence_items=evidence_items,
            has_url=norm_url_resp is not None,
            threat_intel_status=threat_intel_resp.status,
            ml_status=ml_status,
        )
        actions_payload = [
            {
                "priority": a.priority,
                "action_code": a.action_code,
                "label": a.label,
                "details": a.details,
            }
            for a in actions
        ]
        analysis_status = (
            "inconclusive"
            if assessment.risk_level == "inconclusive"
            else ("degraded" if threat_intel_resp.status in {"degraded", "unavailable"} else "completed")
        )
    model_info_payload = {
        "engine_version": ENGINE_VERSION,
        "ruleset_version": RULESET_VERSION,
        "url_model_version": url_model_version,
        "message_model_version": msg_model_version,
        "ml_status": ml_status,
    }
    threat_intel_payload = threat_intel_resp.model_dump()
    settings = get_settings()
    retention_expires_at = datetime.now(UTC) + timedelta(days=settings.scam_scan_retention_days)

    _ensure_active_model_version(
        db,
        url_model_version=url_model_version,
        msg_model_version=msg_model_version,
    )

    scan = ScamScan(
        user_id=user.id,
        scan_type=scan_type,
        input_fingerprint=input_fingerprint,
        normalized_host=normalized_host,
        redacted_preview=redacted_preview,
        channel=channel,
        risk_score=assessment.risk_score,
        risk_level=assessment.risk_level,
        analysis_status=analysis_status,
        confidence=assessment.confidence,
        uncertainty_state=assessment.uncertainty_state,
        scam_category=assessment.scam_category,
        model_version=ENGINE_VERSION,
        ruleset_version=RULESET_VERSION,
        summary_explanation=summary,
        recommended_actions_json=actions_payload,
        model_info_json=model_info_payload,
        threat_intel_json=threat_intel_payload,
        retention_expires_at=retention_expires_at,
    )
    db.add(scan)
    db.flush()

    for ev in assessment.prioritized_evidence:
        db.add(
            ScamScanIndicator(
                scan_id=scan.id,
                code=ev.code,
                category=ev.category,
                severity=ev.severity,
                title=ev.title,
                evidence=ev.evidence[:512],
                weight=ev.weight,
            )
        )

    record_audit_event(
        db,
        actor_id=user.id,
        action=f"scam_scan.{scan_type}",
        resource_type="scam_scan",
        resource_id=str(scan.id),
        metadata={
            "risk_level": assessment.risk_level,
            "risk_score": assessment.risk_score,
            "uncertainty_state": assessment.uncertainty_state,
            "engine_version": ENGINE_VERSION,
        },
    )
    db.commit()
    db.refresh(scan)
    logger.info(
        "Scam scan completed scan_id=%s type=%s status=%s risk_level=%s score=%d fp=%s",
        scan.id,
        scan.scan_type,
        scan.analysis_status,
        scan.risk_level,
        scan.risk_score,
        scan.input_fingerprint[:12],
    )

    return ScamScanResponse(
        scan_id=scan.id,
        scan_type=scan_type,  # type: ignore[arg-type]
        created_at=scan.created_at,
        normalized_url=norm_url_resp,
        redacted_preview=redacted_preview,
        detected_language=detected_language,
        language_supported=language_supported,
        risk_score=scan.risk_score,
        risk_level=scan.risk_level,  # type: ignore[arg-type]
        classification=assessment.classification,  # type: ignore[arg-type]
        analysis_status=scan.analysis_status,
        confidence=scan.confidence,
        uncertainty_state=scan.uncertainty_state,
        uncertainty_statement=uncertainty_statement,
        scam_category=scan.scam_category,
        reason_codes=list(assessment.reason_codes),
        retention_expires_at=scan.retention_expires_at,
        indicators=[
            IndicatorResponse(
                code=e.code,
                category=e.category,
                severity=e.severity,
                title=e.title,
                evidence=e.evidence,
                weight=e.weight,
                rule_version=e.rule_version,
            )
            for e in assessment.prioritized_evidence
        ],
        extracted_observables=extracted_obs,
        embedded_urls=embedded_urls or [],
        url_features=url_features,
        threat_intel_summary=threat_intel_resp,
        summary_explanation=scan.summary_explanation,
        recommended_actions=[RecommendedActionResponse(**a) for a in actions_payload],
        model_info=ModelInfoResponse(**model_info_payload),
    )


def analyze_url_scan(
    db: Session,
    *,
    user: User,
    raw_url: str,
    include_threat_intel: bool = True,
) -> ScamScanResponse:
    norm = normalize_url(raw_url)
    lex = analyze_url_lexical(norm)
    intel = check_url_threat_intel(
        ascii_host=norm.ascii_host,
        url_fingerprint=norm.url_fingerprint,
        canonical_url=f"{norm.scheme or 'https'}://{norm.ascii_host}{norm.path or '/'}",
        include_threat_intel=include_threat_intel,
    )
    ml = score_url_ml(f"{norm.ascii_host}{norm.path}")

    evidence = [
        EvidenceItem(
            code=s.code,
            category="url_lexical",
            severity=s.severity,
            title=s.title,
            evidence=s.evidence,
            weight=s.weight,
            rule_version=s.rule_version,
        )
        for s in lex.signals
    ]
    for reason in intel.matched_reasons:
        is_malware_feed = "urlhaus" in reason.lower() or "malware" in reason.lower()
        evidence.append(
            EvidenceItem(
                code="THREAT_INTEL_MATCH",
                category="threat_intel",
                severity="critical",
                title=(
                    "Matched URLhaus malware-distribution intelligence"
                    if is_malware_feed
                    else "Matched threat-intelligence feed"
                ),
                evidence=reason,
                weight=45,
                rule_version=RULESET_VERSION,
            )
        )

    norm_resp = NormalizedUrlResponse(
        scheme=norm.scheme,
        ascii_host=norm.ascii_host,
        unicode_host=norm.unicode_host,
        registrable_domain=norm.registrable_domain or None,
        subdomain=norm.subdomain or None,
        is_idn=norm.is_idn,
        path_redacted=norm.path[:128],
        url_fingerprint=norm.url_fingerprint,
    )
    intel_resp = ThreatIntelResponse(
        checked=intel.checked,
        status=intel.status,
        matches=intel.matches,
        provider_ids=list(intel.provider_ids),
        is_synthetic=intel.is_synthetic,
        cache_hit=intel.cache_hit,
        freshness_seconds=intel.freshness_seconds,
    )
    has_urlhaus_match = intel.matches > 0 and any("urlhaus" in r.lower() for r in intel.matched_reasons)
    if has_urlhaus_match and not lex.signals:
        scam_cat = "malware_distribution"
    elif evidence or intel.matches > 0:
        scam_cat = "credential_phishing"
    else:
        scam_cat = "unclassified"
    return _persist_and_build_response(
        db,
        user=user,
        scan_type="url",
        input_fingerprint=norm.url_fingerprint,
        normalized_host=norm.ascii_host or None,
        redacted_preview=None,
        channel=None,
        norm_url_resp=norm_resp,
        evidence_items=evidence,
        extracted_obs=[],
        threat_intel_resp=intel_resp,
        ml_prob=ml.probability,
        ml_status=ml.status,
        url_model_version=URL_MODEL_VERSION,
        msg_model_version=None,
        scam_category=scam_cat,
        input_length=len(norm.ascii_host) + len(norm.path),
        url_features=lex.features,
    )


def analyze_message_scan(
    db: Session,
    *,
    user: User,
    message_text: str,
    channel: str = "other",
    include_threat_intel: bool = True,
    explicit_url: str | None = None,
) -> ScamScanResponse:
    settings = get_settings()
    msg_res = analyze_message_text(message_text)
    if not msg_res.language_supported:
        fp = hashlib.sha256(msg_res.normalized_text.encode("utf-8", errors="replace")).hexdigest()
        return _persist_and_build_response(
            db,
            user=user,
            scan_type="combined" if explicit_url else "message",
            input_fingerprint=fp,
            normalized_host=None,
            redacted_preview=msg_res.redacted_preview,
            channel=channel,
            norm_url_resp=None,
            evidence_items=[],
            extracted_obs=[],
            threat_intel_resp=ThreatIntelResponse(
                checked=False,
                status="skipped",
                matches=0,
                provider_ids=[],
                is_synthetic=True,
                cache_hit=False,
                freshness_seconds=0,
            ),
            ml_prob=None,
            ml_status="skipped_unsupported_language",
            url_model_version=None,
            msg_model_version=MESSAGE_MODEL_VERSION,
            scam_category="unsupported_language",
            input_length=len(msg_res.normalized_text),
            detected_language=msg_res.detected_language,
            language_supported=False,
            embedded_urls=[],
        )

    extracted_urls, observables = extract_indicators(
        msg_res.normalized_text, max_urls=settings.scam_max_urls_per_message
    )
    if explicit_url and explicit_url.strip():
        u = explicit_url.strip()
        if u not in extracted_urls:
            extracted_urls.insert(0, u)
            extracted_urls = extracted_urls[: settings.scam_max_urls_per_message]

    evidence: list[EvidenceItem] = [
        EvidenceItem(
            code=s.code,
            category="message_text",
            severity=s.severity,
            title=s.title,
            evidence=s.evidence,
            weight=s.weight,
            rule_version=s.rule_version,
        )
        for s in msg_res.signals
    ]

    norm_resp: NormalizedUrlResponse | None = None
    embedded_url_summaries: list[EmbeddedUrlSummaryResponse] = []
    total_intel_matches = 0
    intel_providers: set[str] = set()
    intel_checked = False
    intel_status = "skipped"
    max_url_ml_prob: float | None = None

    for raw_u in extracted_urls:
        norm = normalize_url(raw_u)
        lex = analyze_url_lexical(norm)
        for s in lex.signals:
            evidence.append(
                EvidenceItem(
                    code=s.code,
                    category="embedded_url",
                    severity=s.severity,
                    title=s.title,
                    evidence=s.evidence,
                    weight=s.weight,
                )
            )
        intel = check_url_threat_intel(
            ascii_host=norm.ascii_host,
            url_fingerprint=norm.url_fingerprint,
            canonical_url=f"{norm.scheme or 'https'}://{norm.ascii_host}{norm.path or '/'}",
            include_threat_intel=include_threat_intel,
        )
        if intel.checked:
            intel_checked = True
            intel_status = intel.status
            intel_providers.update(intel.provider_ids)
        total_intel_matches += intel.matches
        for reason in intel.matched_reasons:
            is_malware_feed = "urlhaus" in reason.lower() or "malware" in reason.lower()
            evidence.append(
                EvidenceItem(
                    code="THREAT_INTEL_MATCH",
                    category="threat_intel",
                    severity="critical",
                    title=(
                        "Embedded URL matched URLhaus malware-distribution intelligence"
                        if is_malware_feed
                        else "Embedded URL matched threat-intelligence feed"
                    ),
                    evidence=reason,
                    weight=45,
                )
            )
        url_ml = score_url_ml(f"{norm.ascii_host}{norm.path}")
        if url_ml.probability is not None:
            max_url_ml_prob = max(max_url_ml_prob or 0.0, url_ml.probability)

        url_ev = [
            EvidenceItem(
                code=s.code,
                category="embedded_url",
                severity=s.severity,
                title=s.title,
                evidence=s.evidence,
                weight=s.weight,
                rule_version=s.rule_version,
            )
            for s in lex.signals
        ]
        url_agg = aggregate_risk(
            evidence_items=url_ev,
            ml_probability=url_ml.probability,
            threat_intel_matches=intel.matches,
            threat_intel_status=intel.status,
            scam_category="credential_phishing",
            input_length=len(norm.ascii_host) + len(norm.path),
        )
        embedded_url_summaries.append(
            EmbeddedUrlSummaryResponse(
                ascii_host=norm.ascii_host,
                registrable_domain=norm.registrable_domain or None,
                risk_score=url_agg.risk_score,
                risk_level=url_agg.risk_level,  # type: ignore[arg-type]
            )
        )

        if norm_resp is None:
            norm_resp = NormalizedUrlResponse(
                scheme=norm.scheme,
                ascii_host=norm.ascii_host,
                unicode_host=norm.unicode_host,
                registrable_domain=norm.registrable_domain or None,
                subdomain=norm.subdomain or None,
                is_idn=norm.is_idn,
                path_redacted=norm.path[:128],
                url_fingerprint=norm.url_fingerprint,
            )

    msg_ml = score_message_ml(msg_res.normalized_text)
    combined_ml_prob = max(msg_ml.probability or 0.0, max_url_ml_prob or 0.0)
    has_ml = msg_ml.probability is not None or max_url_ml_prob is not None
    ml_status = "ready" if has_ml else "fallback_insufficient_tokens"

    scan_type = "combined" if explicit_url else "message"
    fp = hashlib.sha256(msg_res.normalized_text.encode("utf-8", errors="replace")).hexdigest()
    intel_resp = ThreatIntelResponse(
        checked=intel_checked,
        status=intel_status,
        matches=total_intel_matches,
        provider_ids=sorted(intel_providers),
        is_synthetic=True,
        cache_hit=False,
        freshness_seconds=0,
    )
    obs_resp = [
        ExtractedObservableResponse(
            indicator_type=o.indicator_type,
            masked_value=o.masked_value,
            fingerprint=o.fingerprint,
        )
        for o in observables
    ]
    return _persist_and_build_response(
        db,
        user=user,
        scan_type=scan_type,
        input_fingerprint=fp,
        normalized_host=norm_resp.ascii_host if norm_resp else None,
        redacted_preview=msg_res.redacted_preview,
        channel=channel,
        norm_url_resp=norm_resp,
        evidence_items=evidence,
        extracted_obs=obs_resp,
        threat_intel_resp=intel_resp,
        ml_prob=combined_ml_prob if has_ml else None,
        ml_status=ml_status,
        url_model_version=URL_MODEL_VERSION if extracted_urls else None,
        msg_model_version=MESSAGE_MODEL_VERSION,
        scam_category=msg_res.scam_category,
        input_length=len(msg_res.normalized_text),
        detected_language=msg_res.detected_language,
        language_supported=msg_res.language_supported,
        embedded_urls=embedded_url_summaries,
    )


def get_scan_history(
    db: Session,
    *,
    user: User,
    limit: int = 20,
    offset: int = 0,
    scan_type: str | None = None,
    risk_level: str | None = None,
) -> ScamScanHistoryResponse:
    base_q = select(ScamScan).where(ScamScan.user_id == user.id)
    count_q = select(func.count()).select_from(ScamScan).where(ScamScan.user_id == user.id)
    if scan_type:
        base_q = base_q.where(ScamScan.scan_type == scan_type)
        count_q = count_q.where(ScamScan.scan_type == scan_type)
    if risk_level:
        base_q = base_q.where(ScamScan.risk_level == risk_level)
        count_q = count_q.where(ScamScan.risk_level == risk_level)

    total = int(db.execute(count_q).scalar_one())
    rows = db.execute(
        base_q.order_by(desc(ScamScan.created_at)).offset(offset).limit(limit)
    ).scalars().all()

    return ScamScanHistoryResponse(
        items=[
            ScamScanHistoryItem(
                scan_id=r.id,
                scan_type=r.scan_type,
                normalized_host=r.normalized_host,
                redacted_preview=r.redacted_preview,
                risk_score=r.risk_score,
                risk_level=r.risk_level,
                confidence=r.confidence,
                uncertainty_state=r.uncertainty_state,
                scam_category=r.scam_category,
                created_at=r.created_at,
            )
            for r in rows
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


def get_scan_detail(db: Session, *, user: User, scan_id: uuid.UUID) -> ScamScanResponse:
    scan = db.get(ScamScan, scan_id)
    if scan is None:
        raise ArthaError(
            code="SCAN_NOT_FOUND",
            message="Scam scan record not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    enforce_ownership(scan.user_id, user)
    indicators = db.execute(
        select(ScamScanIndicator).where(ScamScanIndicator.scan_id == scan.id)
    ).scalars().all()

    ti_summary = ThreatIntelResponse(**scan.threat_intel_json)
    model_info = ModelInfoResponse(**scan.model_info_json)
    pseudo_agg = aggregate_risk(
        evidence_items=[],
        ml_probability=None,
        threat_intel_matches=ti_summary.matches,
        threat_intel_status=ti_summary.status,
        scam_category=scan.scam_category,
        input_length=20,
    )
    uncertainty_statement = build_uncertainty_statement(
        assessment=pseudo_agg,
        threat_intel_status=ti_summary.status,
        ml_status=model_info.ml_status,
    )

    return ScamScanResponse(
        scan_id=scan.id,
        scan_type=scan.scan_type,  # type: ignore[arg-type]
        created_at=scan.created_at,
        normalized_url=(
            NormalizedUrlResponse(
                scheme="https",
                ascii_host=scan.normalized_host,
                unicode_host=scan.normalized_host,
                is_idn="xn--" in scan.normalized_host,
                path_redacted="/",
                url_fingerprint=scan.input_fingerprint,
            )
            if scan.normalized_host
            else None
        ),
        redacted_preview=scan.redacted_preview,
        risk_score=scan.risk_score,
        risk_level=scan.risk_level,  # type: ignore[arg-type]
        classification=derive_classification(scan.risk_level, scan.uncertainty_state),  # type: ignore[arg-type]
        analysis_status=scan.analysis_status,
        confidence=scan.confidence,
        uncertainty_state=scan.uncertainty_state,
        uncertainty_statement=uncertainty_statement,
        scam_category=scan.scam_category,
        reason_codes=[i.code for i in indicators],
        retention_expires_at=scan.retention_expires_at,
        indicators=[
            IndicatorResponse(
                code=i.code,
                category=i.category,
                severity=i.severity,
                title=i.title,
                evidence=i.evidence,
                weight=i.weight,
            )
            for i in indicators
        ],
        extracted_observables=[],
        threat_intel_summary=ti_summary,
        summary_explanation=scan.summary_explanation,
        recommended_actions=[
            RecommendedActionResponse(**a) for a in scan.recommended_actions_json
        ],
        model_info=model_info,
    )


def submit_scan_feedback(
    db: Session,
    *,
    user: User,
    scan_id: uuid.UUID,
    payload: FeedbackCreateRequest,
) -> FeedbackResponse:
    scan = db.get(ScamScan, scan_id)
    if scan is None:
        raise ArthaError(
            code="SCAN_NOT_FOUND",
            message="Scam scan record not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    enforce_ownership(scan.user_id, user)

    redacted_notes = (
        redact_sensitive_message_text(payload.notes.strip())[:1000] if payload.notes else None
    )
    fb = ScamScanFeedback(
        scan_id=scan.id,
        user_id=user.id,
        label=payload.label,
        reason_code=payload.reason_code,
        notes_redacted=redacted_notes,
    )
    db.add(fb)
    record_audit_event(
        db,
        actor_id=user.id,
        action="scam_scan.feedback",
        resource_type="scam_scan",
        resource_id=str(scan.id),
        metadata={"label": payload.label},
    )
    db.commit()
    db.refresh(fb)
    return FeedbackResponse(
        feedback_id=fb.id,
        scan_id=fb.scan_id,
        label=fb.label,
        created_at=fb.created_at,
    )
