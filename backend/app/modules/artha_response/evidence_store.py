"""Secure evidence file storage, validation, and SHA-256 integrity verification."""

import hashlib
import uuid
from pathlib import Path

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


def validate_and_store_evidence_file(
    *,
    case_id: uuid.UUID,
    original_filename: str | None,
    content_type: str | None,
    content: bytes,
    storage_root: Path | None = None,
) -> tuple[str, str, str, int, str]:
    """Validate file size, MIME/extension, and content; store outside web root with SHA-256."""
    if not content:
        raise ValueError("Uploaded evidence file is empty.")
    if len(content) > MAX_EVIDENCE_BYTES:
        raise ValueError("Uploaded evidence file exceeds maximum size of 10 MB.")

    mime = (content_type or "application/octet-stream").split(";")[0].strip().lower()
    if mime not in ALLOWED_MIME_TO_EXT:
        raise ValueError(f"Unsupported or prohibited evidence MIME type: {mime}")

    safe_orig = Path(original_filename or "evidence.bin").name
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
    if mime == "application/pdf" and not content.startswith(b"%PDF-"):
        raise ValueError("File content does not match PDF signature.")

    sha256_hex = hashlib.sha256(content).hexdigest()
    root = (storage_root or EVIDENCE_STORAGE_ROOT).resolve()
    case_dir = (root / str(case_id)).resolve()
    if not case_dir.is_relative_to(root):
        raise ValueError("Invalid evidence storage path.")
    case_dir.mkdir(parents=True, exist_ok=True)

    stored_name = f"{uuid.uuid4().hex}{ext}"
    target_path = (case_dir / stored_name).resolve()
    if not target_path.is_relative_to(case_dir):
        raise ValueError("Path traversal detected.")

    target_path.write_bytes(content)
    return safe_orig[:255], stored_name, mime, len(content), sha256_hex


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
    target = (case_dir / stored_filename).resolve()
    if not target.is_relative_to(case_dir) or not target.is_file():
        return False, None, None

    data = target.read_bytes()
    actual_sha = hashlib.sha256(data).hexdigest()
    return actual_sha == expected_sha256, data, actual_sha
