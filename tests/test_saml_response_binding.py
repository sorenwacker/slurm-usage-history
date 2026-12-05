"""SAML responses are accepted only for a login this browser started, and production settings must be strict."""

import json
import logging
from typing import ClassVar

import jwt
import onelogin.saml2.auth
import pytest
from backend.app.api import saml as saml_api
from backend.app.core import saml_auth
from backend.app.core.config import get_settings
from fastapi import FastAPI
from fastapi.testclient import TestClient

SECRET = "test-secret-key-for-saml-session-tokens-0123456789"


class FakeAuth:
    """Stands in for OneLogin_Saml2_Auth; records the request ID the ACS validates against."""

    in_response_to: str | None = "ONELOGIN_req1"
    seen_request_ids: ClassVar[list] = []

    def __init__(self, request_data, _settings):
        self.request_data = request_data

    @staticmethod
    def login(**_kwargs):
        return "https://idp.example.org/sso"

    @staticmethod
    def get_last_request_id():
        return "ONELOGIN_req1"

    def process_response(self, request_id=None):
        FakeAuth.seen_request_ids.append(request_id)

    def get_errors(self):
        return []

    def is_authenticated(self):
        return True

    def get_last_response_in_response_to(self):
        return FakeAuth.in_response_to

    def get_attributes(self):
        return {"mail": ["user@example.org"]}

    def get_nameid(self):
        return "user"

    def get_session_index(self):
        return "s1"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("ENABLE_SAML", "true")
    monkeypatch.setenv("SECRET_KEY", SECRET)
    monkeypatch.setattr(get_settings(), "environment", "production")
    monkeypatch.setattr(onelogin.saml2.auth, "OneLogin_Saml2_Auth", FakeAuth)
    monkeypatch.setattr(saml_auth, "load_saml_settings", dict)
    monkeypatch.setattr(saml_api, "init_saml_auth", lambda _request: FakeAuth({}, {}))
    FakeAuth.in_response_to = "ONELOGIN_req1"
    FakeAuth.seen_request_ids = []
    app = FastAPI()
    app.include_router(saml_api.router, prefix="/saml")
    return TestClient(app, base_url="https://testserver", follow_redirects=False)


def test_login_then_acs_is_accepted_and_bound_to_the_request(client):
    assert client.get("/saml/login").status_code == 302

    response = client.post("/saml/acs", data={"SAMLResponse": "x"})

    assert response.status_code == 302
    assert "session_token" in response.cookies
    assert FakeAuth.seen_request_ids == ["ONELOGIN_req1"]


def test_acs_without_a_started_login_is_rejected(client):
    response = client.post("/saml/acs", data={"SAMLResponse": "x"})

    assert response.status_code == 400
    assert "session_token" not in response.cookies
    assert FakeAuth.seen_request_ids == []


def test_unsolicited_response_is_rejected(client):
    client.get("/saml/login")
    FakeAuth.in_response_to = None

    response = client.post("/saml/acs", data={"SAMLResponse": "x"})

    assert response.status_code == 400
    assert "session_token" not in response.cookies


def test_forged_login_state_cookie_is_rejected(client):
    attacker_key = "an-attacker-key-that-is-not-the-server-secret-key"
    forged = jwt.encode({"rid": "ONELOGIN_req1"}, attacker_key, algorithm="HS256")
    client.cookies.set("saml_request", forged, domain="testserver.local")

    response = client.post("/saml/acs", data={"SAMLResponse": "x"})

    assert response.status_code == 400
    assert FakeAuth.seen_request_ids == []


def test_login_state_is_single_use(client):
    client.get("/saml/login")
    client.post("/saml/acs", data={"SAMLResponse": "x"})

    response = client.post("/saml/acs", data={"SAMLResponse": "x"})

    assert response.status_code == 400


@pytest.mark.parametrize(
    "change",
    [
        {"strict": False},
        {"debug": True},
    ],
)
def test_production_refuses_lax_saml_settings(tmp_path, monkeypatch, change):
    base = {"strict": True, "debug": False, "sp": {}, "idp": {}, "security": {"wantAssertionsSigned": True}}
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({**base, **change}))
    monkeypatch.setenv("SAML_SETTINGS_PATH", str(path))
    monkeypatch.setattr(get_settings(), "environment", "production")

    with pytest.raises(ValueError, match="SAML settings"):
        saml_auth.load_saml_settings()


def test_production_accepts_strict_settings_without_a_security_block(tmp_path, monkeypatch):
    # The deployment template has no security block; python3-saml rejects unsigned responses regardless
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"strict": True, "debug": False, "sp": {}, "idp": {}}))
    monkeypatch.setenv("SAML_SETTINGS_PATH", str(path))
    monkeypatch.setattr(get_settings(), "environment", "production")

    assert saml_auth.load_saml_settings()["strict"] is True


def test_development_accepts_lax_saml_settings(tmp_path, monkeypatch):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"strict": False, "debug": True, "sp": {}, "idp": {}, "security": {}}))
    monkeypatch.setenv("SAML_SETTINGS_PATH", str(path))
    monkeypatch.setattr(get_settings(), "environment", "development")

    assert saml_auth.load_saml_settings()["strict"] is False


def test_a_login_logs_attribute_names_but_no_values(client, caplog):
    # The journal kept every user's NameID and attribute values; names are enough to diagnose attribute release
    caplog.set_level(logging.DEBUG)
    client.get("/saml/login")

    client.post("/saml/acs", data={"SAMLResponse": "x"})

    assert "mail" in caplog.text
    assert "user@example.org" not in caplog.text
