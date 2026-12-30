"""SHA-256 evidence manifest generation and tamper-detection verification.

Note: SHA-256 manifests detect accidental or unauthorized file modification;
they are integrity checksums rather than asymmetric digital signatures.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def write_integrity_manifest(
    eval_dir: Path,
    *,
    evaluation_id: str,
    dataset_sha256: str,
    evidence_record_count: int,
    detector_version: str = "m2-1.0.0",
    config_version: str = "shadow-cfg-1.0",
    evaluated_at: datetime | None = None,
) -> Path:
    tracked_names = ("executive_summary.json", "evidence_bundle.jsonl", "bank_pilot_brief.md")
    files_meta: dict[str, dict[str, Any]] = {}
    for name in tracked_names:
        fpath = eval_dir / name
        if not fpath.is_file():
            raise FileNotFoundError(f"Expected evidence artifact missing: {name}")
        files_meta[name] = {
            "sha256": sha256_file(fpath),
            "size_bytes": fpath.stat().st_size,
        }

    manifest = {
        "evaluation_id": evaluation_id,
        "detector_version": detector_version,
        "config_version": config_version,
        "dataset_sha256": dataset_sha256,
        "evidence_record_count": evidence_record_count,
        "evaluated_at": (evaluated_at or datetime.now(UTC)).isoformat(),
        "integrity_note": (
            "SHA-256 checksums detect file modification; not a cryptographic digital signature."
        ),
        "files": files_meta,
    }
    manifest_path = eval_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8")
    return manifest_path


def verify_integrity_manifest(eval_dir: Path) -> tuple[bool, list[str]]:
    manifest_path = eval_dir / "manifest.json"
    if not manifest_path.is_file():
        return False, ["manifest.json is missing."]
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False, ["manifest.json is unreadable or invalid JSON."]

    errors: list[str] = []
    files_meta = manifest.get("files", {})
    if not isinstance(files_meta, dict) or not files_meta:
        return False, ["manifest.json has no tracked files."]

    for name, meta in files_meta.items():
        fpath = eval_dir / name
        if not fpath.is_file():
            errors.append(f"Missing file: {name}")
            continue
        actual_hash = sha256_file(fpath)
        if actual_hash != meta.get("sha256"):
            errors.append(f"SHA-256 mismatch for {name}")
        if fpath.stat().st_size != meta.get("size_bytes"):
            errors.append(f"Size mismatch for {name}")

    return len(errors) == 0, errors
