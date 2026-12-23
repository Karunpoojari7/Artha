"""Secure evidence file storage, atomic writes, validation, and SHA-256 integrity verification."""

import hashlib
import os
import re
import tempfile
import uuid
from pathlib import Path

from app.modules.artha_response.evidence_crypto import (
    ENVELOPE_MAGIC,
    open_evidence_envelope,
    seal_evidence_envelope,
)

EVIDENCE_STORAGE_ROOT = Path(__file__).resolve().parents[3] / ".artha_evidence"
MAX_EVIDENCE_BYTES = 10 * 1024 * 1024  # 10 MB

ALLOWED_MIME_TO_EXT: dict[str, set[str]] = {
    "image/png": {".png"},
    "image/jpeg": {".jpg", ".jpeg"},
    "application/pdf": {".pdf"},
    "text/plain": {".txt"},
    "text/csv": {".csv"},
    "application/json": {".json"},
}

_PROHIBITED_SIGNATURES = (
    b"MZ",       # Windows PE/EXE/DLL
    b"\x7fELF",  # Linux ELF binary
    b"#!",       # Shell/script shebang
    b"<script",  # HTML/JS script tag
    b"<?php",    # PHP script
)

_PROHIBITED_PDF_TOKENS = (b"/javascript", b"/js", b"/launch", b"/openaction", b"/aa")
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def sanitize_download_filename(name: str | None) -> str:
    """Sanitize filename for safe Content-Disposition headers."""
    base = Path(name or "evidence.bin").name
    cleaned = _SAFE_FILENAME_RE.sub("_", base).strip("._")
    return (cleaned or "evidence.bin")[:200]


def validate_and_store_evidence_file(
    *,
    case_id: uuid.UUID,
    original_filename: str | None,
    content_type: str | None,
    content: bytes,
    storage_root: Path | None = None,
) -> tuple[str, str, str, int, str]:
    """Validate file size, MIME/extension, and content; store atomically outside web root."""
    if not content:
        raise ValueError("Uploaded evidence file is empty.")
    if len(content) > MAX_EVIDENCE_BYTES:
        raise ValueError("Uploaded evidence file exceeds maximum size of 10 MB.")

    mime = (content_type or "application/octet-stream").split(";")[0].strip().lower()
    if mime not in ALLOWED_MIME_TO_EXT:
        raise ValueError(f"Unsupported or prohibited evidence MIME type: {mime}")

    safe_orig = sanitize_download_filename(original_filename)
    ext = Path(safe_orig).suffix.lower()
    if ext not in ALLOWED_MIME_TO_EXT[mime]:
        raise ValueError(f"File extension '{ext}' does not match declared MIME type '{mime}'.")

    head_lower = content[:256].lstrip().lower()
    for sig in _PROHIBITED_SIGNATURES:
        if head_lower.startswith(sig.lower()):
            raise ValueError("Executable or script content is prohibited in evidence uploads.")

    if mime == "image/png" and not content.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("File content does not match PNG signature.")
    if mime == "image/jpeg" and not content.startswith(b"\xff\xd8\xff"):
        raise ValueError("File content does not match JPEG signature.")
    if mime == "application/pdf":
        if not content.startswith(b"%PDF-") or b"%%EOF" not in content[-1024:]:
            raise ValueError("Malformed PDF: missing valid %PDF- header or %%EOF trailer.")
        lowered_pdf = content.lower()
        if any(tok in lowered_pdf for tok in _PROHIBITED_PDF_TOKENS):
            raise ValueError("PDF contains prohibited active script or launch actions.")

    sha256_hex = hashlib.sha256(content).hexdigest()
    root = (storage_root or EVIDENCE_STORAGE_ROOT).resolve()
    if root.is_symlink():
        raise ValueError("Evidence storage root must not be a symlink.")
    case_dir = (root / str(case_id)).resolve()
    if not case_dir.is_relative_to(root) or case_dir.is_symlink():
        raise ValueError("Invalid evidence storage path.")
    case_dir.mkdir(parents=True, exist_ok=True)

    stored_name = f"{uuid.uuid4().hex}{ext}"
    target_path = (case_dir / stored_name).resolve()
    if not target_path.is_relative_to(case_dir) or target_path.is_symlink():
        raise ValueError("Path traversal or symlink detected.")

    # Encrypt plaintext using AEAD envelope (AES-256-GCM) before atomic disk write
    aad = f"{case_id}:{stored_name}".encode()
    sealed_bytes = seal_evidence_envelope(content, aad=aad)

    # Atomic write via temp file in same directory + os.replace
    fd, tmp_name = tempfile.mkstemp(dir=case_dir, prefix=".tmp_", suffix=ext)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(sealed_bytes)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, target_path)
    except Exception:
        Path(tmp_name).unlink(missing_ok=True)
        raise

    return safe_orig[:255], stored_name, mime, len(content), sha256_hex


def delete_evidence_file(
    *,
    case_id: uuid.UUID,
    stored_filename: str,
    storage_root: Path | None = None,
) -> None:
    """Best-effort cleanup of an evidence file if database registration rolls back."""
    root = (storage_root or EVIDENCE_STORAGE_ROOT).resolve()
    case_dir = (root / str(case_id)).resolve()
    target = (case_dir / stored_filename).resolve()
    if target.is_relative_to(case_dir) and not target.is_symlink():
        target.unlink(missing_ok=True)


def verify_and_read_evidence_file(
    *,
    case_id: uuid.UUID,
    stored_filename: str,
    expected_sha256: str,
    storage_root: Path | None = None,
) -> tuple[bool, bytes | None, str | None]:
    """Read stored evidence file and verify its SHA-256 digest against recorded hash."""
    root = (storage_root or EVIDENCE_STORAGE_ROOT).resolve()
    case_dir = (root / str(case_id)).resolve()
    target = (case_dir / stored_filename)
    if target.is_symlink():
        return False, None, None
    resolved_target = target.resolve()
    if not resolved_target.is_relative_to(case_dir) or not resolved_target.is_file():
        return False, None, None

    raw_disk = resolved_target.read_bytes()
    if raw_disk.startswith(ENVELOPE_MAGIC):
        aad = f"{case_id}:{stored_filename}".encode()
        ok, plaintext = open_evidence_envelope(raw_disk, aad=aad)
        if not ok or plaintext is None:
            return False, None, None
        data = plaintext
    else:
        data = raw_disk
    actual_sha = hashlib.sha256(data).hexdigest()
    return actual_sha == expected_sha256, data, actual_sha
