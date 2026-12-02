"""Which SAML identities are admins: only IdP-scoped identifiers may match the admin lists."""

import pytest
from backend.app.api import admin as admin_api
from backend.app.api import saml as saml_api
from backend.app.core import saml_auth
from backend.app.core.config import get_settings
from fastapi import FastAPI
from fastapi.testclient import TestClient

EPPN_OID = "urn:oid:1.3.6.1.4.1.5923.1.1.1.6"


@pytest.fixture
def make_client(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)  # no data/clusters.json: admin lists come from settings
    monkeypatch.setattr(get_settings(), "superadmin_emails", "jdoe@tudelft.nl")
    monkeypatch.setattr(get_settings(), "admin_emails", "")

    def build(user):
        async def current_user(session_token=None):
            return user

        monkeypatch.setattr(saml_auth, "get_current_user_saml", current_user)
        app = FastAPI()
        app.include_router(admin_api.router, prefix="/api/admin")
        app.include_router(saml_api.router, prefix="/saml")
        app.dependency_overrides[saml_api.get_current_user_saml] = current_user
        return TestClient(app)

    return build


def test_uid_from_another_institution_is_not_admin(make_client):
    client = make_client({"username": "jdoe", "attributes": {"uid": ["jdoe"], "mail": ["jdoe@other.example"]}})

    assert client.get("/api/admin/saml-token").status_code == 403
    assert client.get("/saml/me").json()["is_admin"] is False


def test_uid_without_any_mail_is_not_admin(make_client):
    client = make_client({"username": "jdoe", "attributes": {"uid": ["jdoe"]}})

    assert client.get("/api/admin/saml-token").status_code == 403
    assert client.get("/saml/me").json()["is_admin"] is False


@pytest.mark.parametrize("attribute", ["eduPersonPrincipalName", EPPN_OID])
def test_scoped_principal_name_matches_admin_list(make_client, attribute):
    client = make_client({"username": "x", "attributes": {attribute: ["jdoe@tudelft.nl"]}})

    response = client.get("/api/admin/saml-token")

    assert response.status_code == 200
    assert response.json()["email"] == "jdoe@tudelft.nl"
    assert client.get("/saml/me").json()["is_admin"] is True


def test_mail_on_admin_list_is_admin(make_client):
    client = make_client({"username": "x", "attributes": {"mail": ["JDoe@tudelft.nl"]}})

    assert client.get("/api/admin/saml-token").status_code == 200
    assert client.get("/saml/me").json()["is_admin"] is True
