from __future__ import annotations

from fastapi.testclient import TestClient

from app.config import get_settings
from app.database import normalize_database_url
from app.main import app


def test_normalize_database_url():
    assert normalize_database_url("postgres://u:p@host:5432/db") == "postgresql+psycopg://u:p@host:5432/db"
    assert normalize_database_url("postgresql://u:p@host:5432/db") == "postgresql+psycopg://u:p@host:5432/db"
    assert (
        normalize_database_url("postgresql+psycopg://u:p@host:5432/db")
        == "postgresql+psycopg://u:p@host:5432/db"
    )
    assert normalize_database_url("sqlite:///./garmin_coach.db") == "sqlite:///./garmin_coach.db"


def test_pin_auth_flow(monkeypatch):
    monkeypatch.setenv("APP_ACCESS_PIN", "202742")
    monkeypatch.setenv("APP_AUTH_SECRET", "test-secret-key")
    get_settings.cache_clear()

    try:
        client = TestClient(app)

        # Health endpoint remains open
        health = client.get("/health")
        assert health.status_code == 200

        # Status shows auth is required and unauthenticated
        status_res = client.get("/api/v1/auth/status")
        assert status_res.status_code == 200
        assert status_res.json() == {"auth_enabled": True, "authenticated": False}

        # Protected API rejects unauthenticated calls
        unauth_res = client.get("/api/v1/dashboard/overview")
        assert unauth_res.status_code == 401

        # Wrong PIN fails
        bad_login = client.post("/api/v1/auth/login", json={"pin": "000000"})
        assert bad_login.status_code == 401

        # Correct PIN issues bearer token
        good_login = client.post("/api/v1/auth/login", json={"pin": "202742"})
        assert good_login.status_code == 200
        token = good_login.json()["access_token"]
        assert token

        # Protected API accepts bearer token
        headers = {"Authorization": f"Bearer {token}"}
        authed_status = client.get("/api/v1/auth/status", headers=headers)
        assert authed_status.status_code == 200
        assert authed_status.json() == {"auth_enabled": True, "authenticated": True}

        authed_dash = client.get("/api/v1/dashboard/overview", headers=headers)
        assert authed_dash.status_code == 200
    finally:
        get_settings.cache_clear()
