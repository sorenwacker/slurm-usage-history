"""After SAML login and logout the dashboard redirects only to itself or to an origin in CORS_ORIGINS."""

from typing import ClassVar

import onelogin.saml2.auth
import pytest
from backend.app.api import saml as saml_api
from backend.app.core import saml_auth
from backend.app.core.config import get_settings
from backend.app.core.saml_auth import safe_redirect_target
from fastapi import FastAPI
from fastapi.testclient import TestClient

from tests.test_saml_response_binding import SECRET, FakeAuth

OWN = "https://dashboard.example.org"
FRONTEND = "http://localhost:3100"

OFF_SITE = [
    "https://evil.example/",
    "http://evil.example",
    "//evil.example/x",
    "/\\evil.example",
    "\\\\evil.example",
    "/\t/evil.example",
    "javascript:alert(1)",
    "https://dashboard.example.org.evil.example/",
    "https://dashboard.example.org@evil.example/",
    "https://user@dashboard.example.org/",
    "http://dashboard.example.org/",
    "https://dashboard.example.org:8443/",
    "admin/login",
    "",
    None,
]


@pytest.mark.parametrize("target", OFF_SITE)
def test_targets_off_the_dashboard_become_the_root(target):
    assert safe_redirect_target(target, OWN, [FRONTEND]) == "/"


@pytest.mark.parametrize(
    "target",
    [
        "/",
        "/admin/login",
        "/?hostname=DAIC&start=2026-01-01#charts",
        "https://dashboard.example.org/admin/login",
        "https://dashboard.example.org",
        "http://localhost:3100/admin/login",
    ],
)
def test_targets_on_the_dashboard_are_kept(target):
    assert safe_redirect_target(target, OWN, [FRONTEND]) == target


class RecordingAuth(FakeAuth):
    """FakeAuth that records the return_to the dashboard hands to the IdP."""

    return_to: ClassVar[list] = []

    @staticmethod
    def login(**kwargs):
        RecordingAuth.return_to.append(kwargs.get("return_to"))
        return "https://idp.example.org/sso"

    @staticmethod
    def logout(**kwargs):
        RecordingAuth.return_to.append(kwargs.get("return_to"))
        return "https://idp.example.org/slo"

    @staticmethod
    def process_slo(**_kwargs):
        return None


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("ENABLE_SAML", "true")
    monkeypatch.setenv("SECRET_KEY", SECRET)
    monkeypatch.setattr(get_settings(), "environment", "production")
    monkeypatch.setattr(get_settings(), "cors_origins", FRONTEND)
    monkeypatch.setattr(onelogin.saml2.auth, "OneLogin_Saml2_Auth", RecordingAuth)
    monkeypatch.setattr(saml_auth, "load_saml_settings", dict)
    monkeypatch.setattr(saml_api, "init_saml_auth", lambda _request: RecordingAuth({}, {}))
    RecordingAuth.return_to = []
    app = FastAPI()
    app.include_router(saml_api.router, prefix="/saml")
    return TestClient(app, base_url="https://testserver", follow_redirects=False)


@pytest.mark.parametrize(("asked", "sent"), [("https://evil.example/", "/"), ("/admin/login", "/admin/login")])
def test_login_hands_the_idp_only_a_dashboard_target(client, asked, sent):
    client.get("/saml/login", params={"redirect_to": asked})

    assert RecordingAuth.return_to == [sent]


@pytest.mark.parametrize(
    ("relay_state", "location"),
    [
        ("https://evil.example/", "/"),
        ("//evil.example", "/"),
        ("/admin/login", "/admin/login"),
        ("https://testserver/admin/login", "https://testserver/admin/login"),
        (f"{FRONTEND}/", f"{FRONTEND}/"),
    ],
)
def test_the_acs_redirects_only_to_the_dashboard(client, relay_state, location):
    client.get("/saml/login")

    response = client.post("/saml/acs", data={"SAMLResponse": "x", "RelayState": relay_state})

    assert response.status_code == 302
    assert response.headers["location"] == location


def test_logout_hands_the_idp_only_a_dashboard_target(client):
    client.get("/saml/logout", params={"redirect_to": "https://evil.example/"})

    assert RecordingAuth.return_to == ["/"]


def test_the_logout_return_redirects_only_to_the_dashboard(client):
    response = client.get("/saml/sls", params={"RelayState": "https://evil.example/"})

    assert response.headers["location"] == "/"


def test_logout_without_saml_redirects_only_to_the_dashboard(client, monkeypatch):
    monkeypatch.setenv("ENABLE_SAML", "false")

    response = client.get("/saml/logout", params={"redirect_to": "https://evil.example/"})

    assert response.headers["location"] == "/"
