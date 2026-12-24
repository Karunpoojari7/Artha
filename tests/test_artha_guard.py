"""Tests for ARTHA GUARD authentication, token rotation, RBAC, BOLA/IDOR, and audit trail."""

import uuid

import pytest
from fastapi import Depends
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.main import create_app
from app.models import AuditEvent, User
from app.modules.artha_guard.dependencies import enforce_ownership, require_roles


def test_register_prevents_mass_assignment_and_duplicates(client: TestClient) -> None:
    # Attempting to inject role="admin" must be rejected
    bad_resp = client.post(
        "/v1/auth/register",
        json={
            "email": "alice@example.test",
            "password": "StrongPassword!123",
            "role": "admin",
        },
    )
    assert bad_resp.status_code == 422

    # Valid registration
    ok_resp = client.post(
        "/v1/auth/register",
        json={
            "email": "Alice@Example.Test",
            "password": "StrongPassword!123",
            "display_name": "Alice",
        },
    )
    assert ok_resp.status_code == 201
    body = ok_resp.json()
    assert body["email"] == "alice@example.test"
    assert body["role"] == "customer"
    assert "password" not in body
    assert "password_hash" not in body

    # Duplicate email rejected
    dup_resp = client.post(
        "/v1/auth/register",
        json={"email": "alice@example.test", "password": "AnotherStrongPassword!123"},
    )
    assert dup_resp.status_code == 409
    assert dup_resp.json()["error"]["code"] == "ACCOUNT_EXISTS"


def test_login_refresh_rotation_and_reuse_detection(
    client: TestClient, test_engine
) -> None:
    client.post(
        "/v1/auth/register",
        json={"email": "bob@example.test", "password": "StrongPassword!123"},
    )

    # Wrong password
    bad_login = client.post(
        "/v1/auth/login",
        json={"identifier": "bob@example.test", "password": "WrongPassword"},
    )
    assert bad_login.status_code == 401
    assert bad_login.json()["error"]["code"] == "INVALID_CREDENTIALS"

    # Valid login
    login_resp = client.post(
        "/v1/auth/mobile/login",
        json={"identifier": "bob@example.test", "password": "StrongPassword!123"},
    )
    assert login_resp.status_code == 200
    tokens_1 = login_resp.json()
    assert tokens_1["token_type"] == "bearer"

    # Rotate refresh token
    refresh_resp = client.post(
        "/v1/auth/mobile/refresh",
        json={"refresh_token": tokens_1["refresh_token"]},
    )
    assert refresh_resp.status_code == 200
    tokens_2 = refresh_resp.json()
    assert tokens_2["refresh_token"] != tokens_1["refresh_token"]

    # Replay old refresh token -> triggers family revocation
    replay_resp = client.post(
        "/v1/auth/mobile/refresh",
        json={"refresh_token": tokens_1["refresh_token"]},
    )
    assert replay_resp.status_code == 401
    assert replay_resp.json()["error"]["code"] == "TOKEN_REUSE_DETECTED"

    # Newer token in same family must now also be revoked
    subsequent_resp = client.post(
        "/v1/auth/mobile/refresh",
        json={"refresh_token": tokens_2["refresh_token"]},
    )
    assert subsequent_resp.status_code == 401

    with Session(test_engine) as session:
        actions = session.scalars(select(AuditEvent.action)).all()
        assert "auth.login_failed" in actions
        assert "auth.login_success" in actions
        assert "auth.refresh" in actions
        assert "auth.refresh_token_reuse_detected" in actions


def test_profile_update_logout_and_deletion_lifecycle(client: TestClient) -> None:
    client.post(
        "/v1/auth/register",
        json={"email": "carol@example.test", "password": "StrongPassword!123"},
    )
    login_resp = client.post(
        "/v1/auth/mobile/login",
        json={"identifier": "carol@example.test", "password": "StrongPassword!123"},
    )
    tokens = login_resp.json()
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}

    # Read /me
    me_resp = client.get("/v1/users/me", headers=headers)
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "carol@example.test"

    # Update permitted fields
    patch_resp = client.patch(
        "/v1/users/me",
        headers=headers,
        json={"display_name": "Carol S.", "preferences": {"notifications_enabled": True}},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["display_name"] == "Carol S."
    assert patch_resp.json()["preferences"]["notifications_enabled"] is True

    # Delete account revokes sessions and blocks further access
    del_resp = client.delete("/v1/users/me", headers=headers)
    assert del_resp.status_code == 200
    assert del_resp.json()["status"] == "deletion_requested"

    after_del_me = client.get("/v1/users/me", headers=headers)
    assert after_del_me.status_code == 401

    after_del_refresh = client.post(
        "/v1/auth/mobile/refresh",
        json={"refresh_token": tokens["refresh_token"]},
    )
    assert after_del_refresh.status_code == 401


def test_logout_revokes_refresh_token(client: TestClient) -> None:
    client.post(
        "/v1/auth/register",
        json={"email": "dave@example.test", "password": "StrongPassword!123"},
    )
    tokens = client.post(
        "/v1/auth/mobile/login",
        json={"identifier": "dave@example.test", "password": "StrongPassword!123"},
    ).json()

    logout_resp = client.post(
        "/v1/auth/mobile/logout",
        json={"refresh_token": tokens["refresh_token"]},
    )
    assert logout_resp.status_code == 204

    refresh_after = client.post(
        "/v1/auth/mobile/refresh",
        json={"refresh_token": tokens["refresh_token"]},
    )
    assert refresh_after.status_code == 401


def test_rbac_and_bola_ownership_enforcement(
    monkeypatch: pytest.MonkeyPatch, test_engine, test_db_path
) -> None:
    monkeypatch.setenv("ARTHA_ENV", "test")
    monkeypatch.setenv("ARTHA_DATABASE_URL", f"sqlite:///{test_db_path}")
    get_settings.cache_clear()

    from sqlalchemy.orm import sessionmaker

    from app.core import database as db_module

    monkeypatch.setattr(db_module, "engine", test_engine)
    monkeypatch.setattr(
        db_module,
        "SessionLocal",
        sessionmaker(bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False),
    )

    app = create_app()

    @app.get("/v1/_test/analyst-only")
    def analyst_only(user: User = Depends(require_roles("analyst", "admin"))) -> dict[str, str]:
        return {"role": user.role}

    @app.get("/v1/_test/owned/{owner_id}")
    def owned_resource(
        owner_id: uuid.UUID,
        user: User = Depends(require_roles("customer", "analyst")),
    ) -> dict[str, str]:
        enforce_ownership(owner_id, user, allow_roles=("analyst",))
        return {"ok": "true"}

    with TestClient(app) as tc:
        reg_a = tc.post(
            "/v1/auth/register",
            json={"email": "usera@example.test", "password": "StrongPassword!123"},
        ).json()
        reg_b = tc.post(
            "/v1/auth/register",
            json={"email": "userb@example.test", "password": "StrongPassword!123"},
        ).json()
        tok_a = tc.post(
            "/v1/auth/login",
            json={"identifier": "usera@example.test", "password": "StrongPassword!123"},
        ).json()["access_token"]

        headers_a = {"Authorization": f"Bearer {tok_a}"}
        # Customer cannot access analyst endpoint
        assert tc.get("/v1/_test/analyst-only", headers=headers_a).status_code == 403
        # Customer A can access own resource
        assert tc.get(f"/v1/_test/owned/{reg_a['id']}", headers=headers_a).status_code == 200
        # Customer A cannot access Customer B resource (BOLA/IDOR)
        assert tc.get(f"/v1/_test/owned/{reg_b['id']}", headers=headers_a).status_code == 403

    get_settings.cache_clear()
