"""Adversarial security, filesystem, custody, and concurrency tests for ARTHA RESPONSE."""

import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models import CaseEvidence, User
from app.modules.artha_response import evidence_store
from app.modules.artha_response import service as response_service


def _reg_login(client: TestClient, email: str) -> dict[str, str]:
    client.post("/v1/auth/register", json={"email": email, "password": "StrongPassword!123"})
    tok = client.post(
        "/v1/auth/login", json={"identifier": email, "password": "StrongPassword!123"}
    ).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


def test_evidence_store_symlink_pdf_polyglot_and_filename_sanitization(tmp_path: Path) -> None:
    case_id = uuid.uuid4()
    vault = tmp_path / "vault"
    vault.mkdir()

    # Path traversal / filename sanitization
    assert "\r" not in evidence_store.sanitize_download_filename('evil"\r\nX-Inject: 1.png')
    assert "/" not in evidence_store.sanitize_download_filename("../../etc/passwd.txt")

    # Malformed PDF (no %%EOF)
    with pytest.raises(ValueError, match="Malformed PDF"):
        evidence_store.validate_and_store_evidence_file(
            case_id=case_id,
            original_filename="bad.pdf",
            content_type="application/pdf",
            content=b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n",
            storage_root=vault,
        )

    # PDF with prohibited /JavaScript action
    with pytest.raises(ValueError, match="prohibited active script"):
        evidence_store.validate_and_store_evidence_file(
            case_id=case_id,
            original_filename="js.pdf",
            content_type="application/pdf",
            content=b"%PDF-1.4\n/JavaScript (app.alert(1))\n%%EOF\n",
            storage_root=vault,
        )

    # Valid minimal PDF succeeds
    _, stored, _, _, sha = evidence_store.validate_and_store_evidence_file(
        case_id=case_id,
        original_filename="valid.pdf",
        content_type="application/pdf",
        content=b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF\n",
        storage_root=vault,
    )
    assert len(sha) == 64

    # Symlink replacement on disk is rejected on read
    stored_path = vault / str(case_id) / stored
    stored_path.unlink()
    outside_target = tmp_path / "secret.txt"
    outside_target.write_text("secret")
    try:
        stored_path.symlink_to(outside_target)
        ok, data, _ = evidence_store.verify_and_read_evidence_file(
            case_id=case_id,
            stored_filename=stored,
            expected_sha256=sha,
            storage_root=vault,
        )
        assert ok is False
        assert data is None
    except OSError:
        # Windows without Developer Mode may disallow unprivileged symlinks; skip symlink assertion
        pass


def test_oversized_upload_orphaned_file_cleanup_custody_and_concurrency(
    client: TestClient, test_engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    vault = tmp_path / "vault"
    monkeypatch.setattr(evidence_store, "EVIDENCE_STORAGE_ROOT", vault)

    headers_a = _reg_login(client, "adv_a@example.test")
    headers_b = _reg_login(client, "adv_b@example.test")
    headers_an = _reg_login(client, "adv_an@example.test")

    with Session(test_engine) as session:
        an = session.scalar(select(User).where(User.email == "adv_an@example.test"))
        ua = session.scalar(select(User).where(User.email == "adv_a@example.test"))
        assert an and ua
        an.role = "analyst"
        an_id = str(an.id)
        ua_id = str(ua.id)
        session.commit()

    case = client.post(
        "/v1/cases",
        headers=headers_a,
        json={"title": "Adversarial case", "description": "Testing upload and custody"},
    ).json()
    case_id = case["id"]

    # 1. Oversized upload (> 10 MB) rejected with 413 during streaming
    oversized = b"\x89PNG\r\n\x1a\n" + (b"\x00" * (10 * 1024 * 1024 + 100))
    resp_big = client.post(
        f"/v1/cases/{case_id}/evidence/upload",
        headers=headers_a,
        data={"category": "screenshot", "title": "Huge PNG", "description": "Too big"},
        files={"file": ("huge.png", oversized, "image/png")},
    )
    assert resp_big.status_code == 413

    # 2. Internal evidence cannot be downloaded by customer (403)
    valid_png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
    ev_int = client.post(
        f"/v1/cases/{case_id}/evidence/upload",
        headers=headers_an,
        data={
            "category": "document",
            "title": "Internal memo",
            "description": "Analyst only",
            "access_classification": "internal",
        },
        files={"file": ("memo.png", valid_png, "image/png")},
    ).json()
    assert (
        client.get(
            f"/v1/cases/{case_id}/evidence/{ev_int['id']}/download", headers=headers_a
        ).status_code
        == 403
    )
    assert (
        client.get(
            f"/v1/cases/{case_id}/evidence/{ev_int['id']}/download", headers=headers_b
        ).status_code
        == 403
    )
    assert (
        client.get(
            f"/v1/cases/{case_id}/evidence/{ev_int['id']}/download", headers=headers_an
        ).status_code
        == 200
    )

    # 3. Custody transfer validation: customer forbidden (403), missing custodian (400),
    # customer target (400), valid analyst transfer (201)
    assert (
        client.post(
            f"/v1/cases/{case_id}/evidence/{ev_int['id']}/custody",
            headers=headers_a,
            json={"event_type": "transferred", "new_custodian_id": an_id, "reason": "Unauthorized"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/v1/cases/{case_id}/evidence/{ev_int['id']}/custody",
            headers=headers_an,
            json={"event_type": "transferred", "reason": "Missing custodian"},
        ).status_code
        == 400
    )
    assert (
        client.post(
            f"/v1/cases/{case_id}/evidence/{ev_int['id']}/custody",
            headers=headers_an,
            json={"event_type": "transferred", "new_custodian_id": ua_id, "reason": "Invalid role"},
        ).status_code
        == 400
    )
    tr_ok = client.post(
        f"/v1/cases/{case_id}/evidence/{ev_int['id']}/custody",
        headers=headers_an,
        json={"event_type": "transferred", "new_custodian_id": an_id, "reason": "Valid transfer"},
    )
    assert tr_ok.status_code == 201
    assert tr_ok.json()["previous_custodian_id"] == an_id

    # 4. Deleted file on disk detected in report & User B cannot access report
    assert client.get(f"/v1/cases/{case_id}/report", headers=headers_b).status_code == 403
    with Session(test_engine) as session:
        rec = session.get(CaseEvidence, uuid.UUID(ev_int["id"]))
        assert rec and rec.stored_filename
        (vault / case_id / rec.stored_filename).unlink()

    rep = client.get(f"/v1/cases/{case_id}/report", headers=headers_a).json()
    assert rep["custody_chain_complete"] is False
    assert rep["evidence_summary"][0]["integrity_status"] == "corrupted_or_missing"

    # 5. Orphaned file cleanup when DB persistence fails
    def _fail_timeline(*args, **kwargs):
        raise SQLAlchemyError("Simulated DB error")

    monkeypatch.setattr(response_service, "_add_timeline", _fail_timeline)
    fail_up = client.post(
        f"/v1/cases/{case_id}/evidence/upload",
        headers=headers_a,
        data={"category": "screenshot", "title": "Orphan test", "description": "Should clean up"},
        files={"file": ("orphan.png", valid_png, "image/png")},
    )
    assert fail_up.status_code == 500
    # Only the original (now unlinked) directory remains empty of new orphan files
    remaining_files = list((vault / case_id).iterdir()) if (vault / case_id).exists() else []
    assert len(remaining_files) == 0


def test_concurrent_case_transition_conflict(
    client: TestClient, test_engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    headers_a = _reg_login(client, "adv_cas_a@example.test")
    headers_an = _reg_login(client, "adv_cas_an@example.test")
    with Session(test_engine) as session:
        an = session.scalar(select(User).where(User.email == "adv_cas_an@example.test"))
        assert an is not None
        an.role = "analyst"
        session.commit()

    case_id = client.post(
        "/v1/cases",
        headers=headers_a,
        json={"title": "CAS conflict test", "description": "Testing concurrent transition"},
    ).json()["id"]

    orig_exec = Session.execute

    class _ZeroRowResult:
        rowcount = 0

    def _mock_exec(self, stmt, *args, **kwargs):
        if "UPDATE investigation_cases" in str(stmt):
            return _ZeroRowResult()
        return orig_exec(self, stmt, *args, **kwargs)

    monkeypatch.setattr(Session, "execute", _mock_exec)
    resp = client.post(
        f"/v1/cases/{case_id}/status",
        headers=headers_an,
        json={"to_status": "IN_PROGRESS", "reason": "Concurrent transition"},
    )
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "CONCURRENT_CASE_CONFLICT"
