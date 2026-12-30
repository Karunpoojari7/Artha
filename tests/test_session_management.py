"""Tests for persistent mobile session management, rotation, reuse detection, and remote revoke."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core import database as db_module
from app.core.rate_limit import auth_rate_limiter
from app.models import RefreshToken


@pytest.fixture(autouse=True)
def _reset_limits() -> None:
    auth_rate_limiter.reset()


def _register_and_mobile_login(client: TestClient, email: str, password: str) -> dict[str, str]:
    reg = client.post(
        "/v1/auth/register",
        json={
            "email": email,
            "password": password,
            "display_name": "Session Test User",
        },
    )
    assert reg.status_code == 201, reg.text
    login = client.post(
        "/v1/auth/mobile/login",
        json={"identifier": email, "password": password},
    )
    assert login.status_code == 200, login.text
    return login.json()


def test_mobile_login_creates_hashed_session_and_rotates_refresh_token(client: TestClient) -> None:
    tokens = _register_and_mobile_login(client, "session.rotate@artha.local", "StrongPass!2026")
    access1 = tokens["access_token"]
    refresh1 = tokens["refresh_token"]
    assert access1
    assert refresh1
    assert tokens["expires_in"] <= 1800

    # Raw refresh token must never be stored in plaintext in the DB.
    with db_module.SessionLocal() as db:
        rows = list(db.scalars(select(RefreshToken)).all())
        assert len(rows) >= 1
        assert all(r.token_hash != refresh1 for r in rows)
        assert any(r.last_used_at is not None for r in rows)

    # Rotate refresh token
    rot = client.post("/v1/auth/mobile/refresh", json={"refresh_token": refresh1})
    assert rot.status_code == 200, rot.text
    rot_body = rot.json()
    refresh2 = rot_body["refresh_token"]
    assert refresh2 != refresh1

    # Replaying consumed refresh1 must trigger family revocation and return 401
    replay = client.post("/v1/auth/mobile/refresh", json={"refresh_token": refresh1})
    assert replay.status_code == 401
    assert replay.json()["error"]["code"] == "TOKEN_REUSE_DETECTED"

    # Subsequent use of refresh2 in the same revoked family must also fail with 401
    after_revoke = client.post("/v1/auth/mobile/refresh", json={"refresh_token": refresh2})
    assert after_revoke.status_code == 401


def test_mobile_logout_revokes_session_server_side(client: TestClient) -> None:
    tokens = _register_and_mobile_login(client, "session.logout@artha.local", "StrongPass!2026")
    refresh = tokens["refresh_token"]

    logout_res = client.post("/v1/auth/mobile/logout", json={"refresh_token": refresh})
    assert logout_res.status_code == 204

    retry_refresh = client.post("/v1/auth/mobile/refresh", json={"refresh_token": refresh})
    assert retry_refresh.status_code == 401


def test_list_and_remote_revoke_session_enforces_ownership(client: TestClient) -> None:
    user_a = _register_and_mobile_login(client, "session.owner@artha.local", "StrongPass!2026")
    user_b = _register_and_mobile_login(client, "session.other@artha.local", "StrongPass!2026")

    # User A lists sessions
    list_res = client.get(
        "/v1/auth/sessions",
        headers={"Authorization": f"Bearer {user_a['access_token']}"},
    )
    assert list_res.status_code == 200, list_res.text
    sessions = list_res.json()
    assert len(sessions) == 1
    session_id = sessions[0]["id"]
    assert sessions[0]["revoked_at"] is None
    assert "last_used_at" in sessions[0]

    # User B cannot revoke User A's session (IDOR -> 404)
    idor_res = client.delete(
        f"/v1/auth/sessions/{session_id}",
        headers={"Authorization": f"Bearer {user_b['access_token']}"},
    )
    assert idor_res.status_code == 404

    # User B cannot revoke a random non-existent session
    missing_res = client.delete(
        f"/v1/auth/sessions/{uuid.uuid4()}",
        headers={"Authorization": f"Bearer {user_b['access_token']}"},
    )
    assert missing_res.status_code == 404

    # User A revokes own session via DELETE /v1/auth/sessions/{session_id}
    del_res = client.delete(
        f"/v1/auth/sessions/{session_id}",
        headers={"Authorization": f"Bearer {user_a['access_token']}"},
    )
    assert del_res.status_code == 200
    assert del_res.json()["revoked_count"] == 1

    # Refresh token for that session is now rejected
    refresh_after = client.post(
        "/v1/auth/mobile/refresh",
        json={"refresh_token": user_a["refresh_token"]},
    )
    assert refresh_after.status_code == 401
