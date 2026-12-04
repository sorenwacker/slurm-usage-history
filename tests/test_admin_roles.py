"""Roles are enforced by the API: the admin panel needs the superadmin role, checked on every request."""

from pathlib import Path

import pytest
from backend.app.api import admin as admin_api
from backend.app.api import saml as saml_api
from backend.app.core import admin_auth, saml_auth
from backend.app.core.config import get_settings
from backend.app.main import app
from fastapi import FastAPI
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

# Admin-prefixed routes that issue the token and therefore cannot require one
TOKEN_ISSUERS = {"/api/admin/login", "/api/admin/saml-token"}
# Routes outside /api/admin that belong to the admin panel
PANEL_ROUTES_ELSEWHERE = {"/api/data/reload"}


def dependency_calls(dependant):
    for sub in dependant.dependencies:
        yield sub.call
        yield from dependency_calls(sub)


def api_routes(routes, prefix=""):
    """(full path, route) for every endpoint; FastAPI 0.143 keeps included routers as wrappers in app.routes."""
    for route in routes:
        if isinstance(route, APIRoute):
            yield prefix + route.path, route
        elif hasattr(route, "original_router"):
            yield from api_routes(route.original_router.routes, prefix + route.include_context.prefix)


def panel_routes():
    return [
        (path, route)
        for path, route in api_routes(app.routes)
        if (path.startswith("/api/admin/") or path in PANEL_ROUTES_ELSEWHERE) and path not in TOKEN_ISSUERS
    ]


PANEL_ROUTES = panel_routes()
PANEL_PARAMS = [pytest.param(path, route, id=f"{sorted(route.methods)[0]} {path}") for path, route in PANEL_ROUTES]


def test_the_inventory_finds_the_admin_panel():
    assert len(PANEL_ROUTES) > 20


def test_the_inventory_matches_the_openapi_schema():
    documented = {path for path in app.openapi()["paths"] if path.startswith("/api/admin/")}
    assert documented - TOKEN_ISSUERS == {path for path, _ in PANEL_ROUTES if path.startswith("/api/admin/")}


@pytest.mark.parametrize(("path", "route"), PANEL_PARAMS)
def test_every_admin_panel_route_requires_a_superadmin(path, route):
    assert admin_auth.get_current_superadmin in set(dependency_calls(route.dependant))


@pytest.fixture
def roles(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "admin_users", "")
    monkeypatch.setattr(settings, "superadmin_emails", "")
    monkeypatch.setattr(settings, "admin_emails", "boss@example.org:superadmin,analyst@example.org:admin")
    return settings


def token_for(subject):
    return {"Authorization": f"Bearer {admin_auth.create_access_token({'sub': subject})}"}


def concrete(path):
    return path.replace("{", "").replace("}", "")


@pytest.mark.parametrize(("path", "route"), PANEL_PARAMS)
def test_an_admin_token_is_refused_on_every_admin_panel_route(roles, path, route):
    client = TestClient(app)
    method = sorted(route.methods)[0]

    response = client.request(method, concrete(path), headers=token_for("analyst@example.org"), json={})

    assert response.status_code == 403, response.text


def test_a_superadmin_token_is_accepted(roles):
    assert TestClient(app).get("/api/admin/admin-emails", headers=token_for("boss@example.org")).status_code == 200


def test_a_password_admin_is_a_superadmin(roles):
    roles.admin_users = "operator:$2b$12$notahashbutnotneededhere"

    assert TestClient(app).get("/api/admin/admin-emails", headers=token_for("operator")).status_code == 200


def test_a_demoted_superadmin_loses_access_before_the_token_expires(roles):
    headers = token_for("boss@example.org")
    roles.admin_emails = "boss@example.org:admin"

    assert TestClient(app).get("/api/admin/admin-emails", headers=headers).status_code == 403


def test_an_unknown_subject_is_unauthenticated(roles):
    assert TestClient(app).get("/api/admin/admin-emails", headers=token_for("mallory")).status_code == 401


@pytest.fixture
def saml_client(roles, monkeypatch):
    def build(mail):
        user = {"username": "x", "attributes": {"mail": [mail]}}

        async def current_user(session_token=None):
            return user

        monkeypatch.setattr(saml_auth, "get_current_user_saml", current_user)
        test_app = FastAPI()
        test_app.include_router(admin_api.router, prefix="/api/admin")
        test_app.include_router(saml_api.router, prefix="/saml")
        test_app.dependency_overrides[saml_api.get_current_user_saml] = current_user
        return TestClient(test_app)

    return build


def test_an_admin_gets_no_admin_panel_token(saml_client):
    client = saml_client("analyst@example.org")

    assert client.get("/api/admin/saml-token").status_code == 403
    me = client.get("/saml/me").json()
    assert (me["is_admin"], me["role"]) == (True, "admin")


def test_a_superadmin_gets_a_token_with_the_superadmin_role(saml_client):
    client = saml_client("boss@example.org")

    response = client.get("/api/admin/saml-token")

    assert response.status_code == 200
    assert response.json()["role"] == "superadmin"
    assert client.get("/saml/me").json()["role"] == "superadmin"


def test_a_user_has_no_role(saml_client):
    me = saml_client("someone@example.org").get("/saml/me").json()

    assert (me["is_admin"], me["role"]) == (False, None)


def test_the_admin_users_page_describes_the_enforced_roles():
    page = (Path(__file__).resolve().parents[1] / "frontend/src/pages/AdminUsers.tsx").read_text()

    assert "no access to this admin panel" in page
    assert "can manage clusters" not in page
    assert "restart" not in page.split("About admin access")[1].split("</ul>")[0].replace("without a restart", "")
