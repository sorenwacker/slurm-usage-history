"""The admin token lives only in an HttpOnly, SameSite=Strict cookie; nothing in the page can read it."""

import pytest
from backend.app.api import admin as admin_api
from backend.app.api import saml as saml_api
from backend.app.core import admin_auth
from backend.app.core.config import get_settings
from fastapi import FastAPI
from fastapi.testclient import TestClient


def client_on(base_url: str) -> TestClient:
    test_app = FastAPI()
    test_app.include_router(admin_api.router, prefix="/api/admin")
    test_app.include_router(saml_api.router, prefix="/saml")
    return TestClient(test_app, base_url=base_url, follow_redirects=False)


@pytest.fixture
def development(monkeypatch):
    monkeypatch.setattr(get_settings(), "environment", "development")
    monkeypatch.delenv("ENABLE_SAML", raising=False)


def cookie_header(response, name: str) -> str:
    return next(v for v in response.headers.get_list("set-cookie") if v.startswith(f"{name}="))


def test_the_token_is_set_as_a_private_cookie_and_not_returned(development):
    response = client_on("http://testserver").get("/api/admin/saml-token")

    header = cookie_header(response, "admin_session")
    token = header.split(";")[0].split("=", 1)[1]
    assert token
    assert token not in response.text
    assert "access_token" not in response.json()
    attributes = {part.strip().lower() for part in header.split(";")[1:]}
    assert {"httponly", "samesite=strict", "path=/api", f"max-age={24 * 60 * 60}"} <= attributes


def test_the_cookie_is_secure_over_https(development):
    header = cookie_header(client_on("https://testserver").get("/api/admin/saml-token"), "admin_session")

    assert "secure" in {part.strip().lower() for part in header.split(";")}


def test_the_cookie_authenticates_admin_requests(development):
    client = client_on("http://testserver")
    client.get("/api/admin/saml-token")

    assert client.get("/api/admin/session").json() == {"role": "superadmin"}
    assert client.get("/api/admin/admin-emails").status_code == 200


def test_a_bearer_header_is_not_accepted(development):
    token = admin_auth.create_access_token({"sub": admin_auth.DEVELOPMENT_ADMIN})

    response = client_on("http://testserver").get("/api/admin/session", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 401


def test_without_the_cookie_there_is_no_session():
    assert client_on("http://testserver").get("/api/admin/session").status_code == 401


def test_signing_out_deletes_the_cookie(development):
    response = client_on("http://testserver").get("/saml/logout")

    attributes = {part.strip().lower() for part in cookie_header(response, "admin_session").split(";")[1:]}
    assert {"max-age=0", "path=/api"} <= attributes
