"""No password login: superadmins sign in through SAML; only development without SAML opens the panel freely."""

from pathlib import Path

import pytest
from backend.app.api import admin as admin_api
from backend.app.core import admin_auth
from backend.app.core.config import Settings, get_settings
from backend.app.main import app
from fastapi import FastAPI
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]


def test_there_is_no_password_login_route():
    assert "/api/admin/login" not in app.openapi()["paths"]


def test_there_are_no_password_admins():
    assert "admin_users" not in Settings.model_fields
    for name in ("authenticate_admin", "verify_password", "get_password_hash"):
        assert not hasattr(admin_auth, name), name
    assert not (ROOT / "backend" / "create_admin.py").exists()


def test_no_password_hashing_dependency_is_declared():
    pyproject = (ROOT / "pyproject.toml").read_text()
    assert "passlib" not in pyproject
    assert "bcrypt" not in pyproject


def test_compose_and_the_admin_login_page_have_no_password_admin():
    assert "ADMIN_USERS" not in (ROOT / "docker-compose.yml").read_text()
    page = (ROOT / "frontend" / "src" / "pages" / "AdminLogin.tsx").read_text()
    assert 'type="password"' not in page
    assert "login(" not in (ROOT / "frontend" / "src" / "api" / "adminClient.ts").read_text()


@pytest.fixture
def token_client():
    test_app = FastAPI()
    test_app.include_router(admin_api.router, prefix="/api/admin")
    return TestClient(test_app)


def test_development_without_saml_issues_a_superadmin_token(token_client, monkeypatch):
    monkeypatch.setattr(get_settings(), "environment", "development")
    monkeypatch.delenv("ENABLE_SAML", raising=False)

    response = token_client.get("/api/admin/saml-token")

    assert response.status_code == 200
    assert response.json()["role"] == "superadmin"
    headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
    assert token_client.get("/api/admin/admin-emails", headers=headers).status_code == 200


def test_production_rules_never_issue_a_token_without_a_saml_session(token_client, monkeypatch):
    monkeypatch.setattr(get_settings(), "environment", "production")
    monkeypatch.delenv("ENABLE_SAML", raising=False)

    assert token_client.get("/api/admin/saml-token").status_code in (401, 403)


def test_the_development_subject_is_refused_once_saml_is_on(token_client, monkeypatch):
    monkeypatch.setattr(get_settings(), "environment", "development")
    monkeypatch.delenv("ENABLE_SAML", raising=False)
    token = token_client.get("/api/admin/saml-token").json()["access_token"]
    monkeypatch.setenv("ENABLE_SAML", "true")

    response = token_client.get("/api/admin/admin-emails", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 401
