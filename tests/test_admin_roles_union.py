"""A role comes from the environment lists and the admin panel's list together (docs/user-guide/configuration.md).

Before, a saved panel list replaced the environment lists, so removing an operator from SUPERADMIN_EMAILS did not
revoke them, and adding one there had no effect.
"""

import pytest
from backend.app.api import admin as admin_api
from backend.app.core.admin_auth import get_current_superadmin
from backend.app.core.config import get_settings
from backend.app.db.clusters import get_cluster_db
from backend.app.models.admin_models import AdminRole
from fastapi import FastAPI
from fastapi.testclient import TestClient


@pytest.fixture
def settings(monkeypatch):
    current = get_settings()
    monkeypatch.setattr(current, "superadmin_emails", "ops@example.org")
    monkeypatch.setattr(current, "admin_emails", "viewer@example.org:admin")
    return current


def test_a_saved_panel_list_adds_to_the_environment_lists(settings):
    get_cluster_db().set_admin_emails(["analyst@example.org"], ["second@example.org"])

    assert settings.get_email_role("ops@example.org") is AdminRole.SUPERADMIN
    assert settings.get_email_role("viewer@example.org") is AdminRole.ADMIN
    assert settings.get_email_role("second@example.org") is AdminRole.SUPERADMIN
    assert settings.get_email_role("analyst@example.org") is AdminRole.ADMIN


def test_removing_an_address_from_the_environment_revokes_it(settings):
    get_cluster_db().set_admin_emails([], ["second@example.org"])
    settings.superadmin_emails = ""

    assert settings.get_email_role("ops@example.org") is None


def test_an_address_in_both_gets_the_higher_role(settings):
    get_cluster_db().set_admin_emails(["ops@example.org"], ["viewer@example.org"])

    assert settings.get_email_role("ops@example.org") is AdminRole.SUPERADMIN
    assert settings.get_email_role("viewer@example.org") is AdminRole.SUPERADMIN


@pytest.fixture
def client(settings):
    app = FastAPI()
    app.include_router(admin_api.router, prefix="/api/admin")
    app.dependency_overrides[get_current_superadmin] = lambda: "ops@example.org"
    return TestClient(app)


def test_the_panel_receives_its_own_entries_and_the_deployment_entries_apart(client):
    get_cluster_db().set_admin_emails(["analyst@example.org"], [])

    lists = client.get("/api/admin/admin-emails").json()

    assert lists["admin_emails"] == ["analyst@example.org"]
    assert lists["superadmin_emails"] == []
    assert lists["deployment"] == {"admin_emails": ["viewer@example.org"], "superadmin_emails": ["ops@example.org"]}


def test_an_empty_panel_list_does_not_show_the_deployment_entries_as_its_own(client):
    lists = client.get("/api/admin/admin-emails").json()

    assert lists["admin_emails"] == []
    assert lists["superadmin_emails"] == []
