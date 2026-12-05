"""Which SAML identities are admins: IdP-scoped identifiers, and the netid only with SAML_UID_DOMAIN."""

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
    monkeypatch.setattr(get_settings(), "saml_uid_domain", "")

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


NAME_CLAIM = "http://schemas.xmlsoap.org/ws/2005/05/identity/claims/name"


@pytest.fixture
def uid_domain(monkeypatch):
    monkeypatch.setattr(get_settings(), "saml_uid_domain", "tudelft.nl")


def test_netid_from_uid_matches_with_a_uid_domain(make_client, uid_domain):
    client = make_client({"username": "jdoe", "attributes": {"uid": ["JDoe"]}})

    response = client.get("/api/admin/saml-token")

    assert response.status_code == 200
    assert response.json()["email"] == "jdoe@tudelft.nl"
    assert client.get("/saml/me").json()["role"] == "superadmin"


def test_netid_from_the_nameid_matches_when_no_name_attribute_is_released(make_client, uid_domain):
    client = make_client({"username": "jdoe", "attributes": {}})

    assert client.get("/api/admin/saml-token").status_code == 200


@pytest.mark.parametrize("attribute", ["username", NAME_CLAIM])
def test_a_free_form_name_attribute_is_never_a_netid(make_client, uid_domain, attribute):
    client = make_client({"username": "jdoe", "attributes": {attribute: ["jdoe"]}})

    assert client.get("/api/admin/saml-token").status_code == 403
    assert client.get("/saml/me").json()["is_admin"] is False


@pytest.mark.parametrize("netid", ["jdoe@other.example", "jdoe tudelft", ""])
def test_a_netid_that_is_not_a_plain_name_is_ignored(make_client, uid_domain, netid):
    client = make_client({"username": netid, "attributes": {"uid": [netid]}})

    assert client.get("/api/admin/saml-token").status_code == 403


def test_me_names_the_compared_netid_address_of_a_user_on_no_list(make_client, uid_domain):
    client = make_client({"username": "asmith", "attributes": {"uid": ["asmith"]}})

    me = client.get("/saml/me").json()

    assert me["is_admin"] is False
    assert me["email"] == "asmith@tudelft.nl"
