"""Calibrated scikit-learn TF-IDF + LogisticRegression baselines with safe artefact loading."""

from __future__ import annotations

import logging
import pickle
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

logger = logging.getLogger("artha.scam_detection.ml")

URL_MODEL_VERSION = "m1-url-tfidf-v1"
MESSAGE_MODEL_VERSION = "m1-msg-tfidf-v1"
FEATURE_SCHEMA_VERSION = "m1-feat-v1"

_DEFAULT_ARTIFACT_DIR = Path(__file__).resolve().parents[4] / ".artha_models" / "model_1"

# Curated synthetic fallback samples (no real customer data).
_SYNTHETIC_URL_TRAIN: tuple[tuple[str, int], ...] = (
    ("sbi-kyc-update.example/login", 1),
    ("hdfc-pan-verify.example/unlock", 1),
    ("npci-refund-claim.example/upi", 1),
    ("paytm-cashback-claim.xyz/verify", 1),
    ("electricity-bill-cut.top/pay", 1),
    ("198.51.100.42/sbi/update.apk", 1),
    ("bit.ly/urgent-kyc-block", 1),
    ("xn--sbi-xyz.example/signin", 1),
    ("icici-reward-points.click/redeem", 1),
    ("uidai-aadhaar-update.icu/otp", 1),
    ("www.sbi.co.in/web/personal-banking", 0),
    ("www.hdfcbank.com/personal/pay/cards", 0),
    ("www.icicibank.com/personal-banking", 0),
    ("www.npci.org.in/what-we-do/upi/product-overview", 0),
    ("www.incometax.gov.in/iec/foportal", 0),
    ("docs.python.org/3/library/urllib.parse.html", 0),
    ("github.com/fastapi/fastapi", 0),
    ("en.wikipedia.org/wiki/Unified_Payments_Interface", 0),
    ("www.rbi.org.in/Scripts/NotificationUser.aspx", 0),
    ("support.google.com/accounts/answer/185839", 0),
)

_SYNTHETIC_MSG_TRAIN: tuple[tuple[str, int], ...] = (
    ("Dear customer your SBI KYC is expired update immediately or account blocked", 1),
    ("Share your 6 digit OTP and UPI PIN to receive cashback refund", 1),
    ("Your electricity will be disconnected tonight call officer and install AnyDesk", 1),
    ("CBI customs parcel seized digital arrest warrant issued pay fine immediately", 1),
    ("Part time job like youtube videos guaranteed return prepaid task income", 1),
    ("Approve UPI collect request and enter MPIN to claim lottery prize", 1),
    ("Download bank_support.apk urgently to prevent PAN card suspension", 1),
    ("TRAI notice your mobile number will be disconnected in 2 hours", 1),
    ("Your monthly bank statement for December is ready in the official app", 0),
    ("Reminder: team standup meeting tomorrow at 10 AM IST on calendar", 0),
    ("Paid Rs 450 to Grocery Store via UPI reference 123456", 0),
    ("Your train ticket PNR is confirmed for departure on Friday", 0),
    ("Happy birthday! Let us meet for dinner this weekend", 0),
    ("Order shipped via courier and will arrive by Tuesday evening", 0),
    ("Please review the quarterly budget spreadsheet before Monday", 0),
    ("Electricity bill payment of Rs 1200 received thank you", 0),
)


@dataclass(frozen=True)
class MlScoreResult:
    probability: float | None
    status: str  # ready | fallback_insufficient_tokens | fallback_model_error
    model_version: str


def load_model_artifact(path: Path) -> Pipeline | None:
    """Safely load a serialized scikit-learn pipeline from disk, returning None on failure."""
    if not path.exists():
        return None
    try:
        with path.open("rb") as fh:
            obj = pickle.load(fh)
        if hasattr(obj, "predict_proba"):
            return obj
    except (OSError, pickle.UnpicklingError, ValueError, EOFError) as exc:
        logger.warning("Failed to load Model 1 artefact %s (%s)", path.name, type(exc).__name__)
    return None


@lru_cache(maxsize=1)
def _get_url_pipeline() -> Pipeline:
    loaded = load_model_artifact(_DEFAULT_ARTIFACT_DIR / "url_logreg_v1.pkl")
    if loaded is not None:
        return loaded
    pipe = Pipeline(
        [
            ("tfidf", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=1)),
            ("clf", LogisticRegression(C=2.0, max_iter=300, random_state=42)),
        ]
    )
    texts = [x[0] for x in _SYNTHETIC_URL_TRAIN]
    labels = [x[1] for x in _SYNTHETIC_URL_TRAIN]
    pipe.fit(texts, labels)
    return pipe


@lru_cache(maxsize=1)
def _get_message_pipeline() -> Pipeline:
    loaded = load_model_artifact(_DEFAULT_ARTIFACT_DIR / "msg_logreg_v1.pkl")
    if loaded is not None:
        return loaded
    pipe = Pipeline(
        [
            ("tfidf", TfidfVectorizer(ngram_range=(1, 2), min_df=1)),
            ("clf", LogisticRegression(C=2.0, max_iter=300, random_state=42)),
        ]
    )
    texts = [x[0] for x in _SYNTHETIC_MSG_TRAIN]
    labels = [x[1] for x in _SYNTHETIC_MSG_TRAIN]
    pipe.fit(texts, labels)
    return pipe


def score_url_ml(canonical_url_text: str) -> MlScoreResult:
    """Return scam probability in [0, 1] for a canonicalised URL string."""
    cleaned = canonical_url_text.strip().lower()
    if len(cleaned) < 5:
        return MlScoreResult(
            probability=None,
            status="fallback_insufficient_tokens",
            model_version=URL_MODEL_VERSION,
        )
    try:
        prob = float(_get_url_pipeline().predict_proba([cleaned])[0][1])
        return MlScoreResult(
            probability=round(prob, 4),
            status="ready",
            model_version=URL_MODEL_VERSION,
        )
    except (ValueError, TypeError, RuntimeError, AttributeError) as exc:  # pragma: no cover - defensive fallback
        logger.warning("URL ML scoring failed (%s); falling back to rules.", type(exc).__name__)
        return MlScoreResult(
            probability=None,
            status="fallback_model_error",
            model_version=URL_MODEL_VERSION,
        )


def score_message_ml(normalized_text: str) -> MlScoreResult:
    """Return scam probability in [0, 1] for normalised message text."""
    cleaned = normalized_text.strip().lower()
    if len(cleaned.split()) < 3:
        return MlScoreResult(
            probability=None,
            status="fallback_insufficient_tokens",
            model_version=MESSAGE_MODEL_VERSION,
        )
    try:
        prob = float(_get_message_pipeline().predict_proba([cleaned])[0][1])
        return MlScoreResult(
            probability=round(prob, 4),
            status="ready",
            model_version=MESSAGE_MODEL_VERSION,
        )
    except (ValueError, TypeError, RuntimeError, AttributeError) as exc:  # pragma: no cover - defensive fallback
        logger.warning("Message ML scoring failed (%s); falling back to rules.", type(exc).__name__)
        return MlScoreResult(
            probability=None,
            status="fallback_model_error",
            model_version=MESSAGE_MODEL_VERSION,
        )


def check_ml_health() -> str:
    """Inspect serialized Model 1 artefacts on disk without fabricating readiness."""
    url_art = load_model_artifact(_DEFAULT_ARTIFACT_DIR / "url_logreg_v1.pkl")
    msg_art = load_model_artifact(_DEFAULT_ARTIFACT_DIR / "msg_logreg_v1.pkl")
    if url_art is not None and msg_art is not None:
        return "ready"
    if url_art is not None or msg_art is not None:
        return "partial_artifact"
    return "synthetic_fallback"
