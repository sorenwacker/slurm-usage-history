"""Per-user data (usernames, filtering and colouring by user) is served to admins only."""

import pytest
from backend.app.api import charts as charts_api
from backend.app.api import dashboard as dashboard_api
from backend.app.core.config import get_settings
from backend.app.core.saml_auth import get_current_user_saml
from fastapi import FastAPI
from fastapi.testclient import TestClient

from tests.test_charts_empty_periods import NoNodes, jobs_on

USER = {"username": "someone", "attributes": {"mail": ["someone@example.org"]}}
ADMIN = {"username": "analyst", "attributes": {"mail": ["analyst@example.org"]}}
SUPERADMIN = {"username": "boss", "attributes": {"mail": ["boss@example.org"]}}
RANGE = {"hostname": "test", "start_date": "2026-09-19", "end_date": "2026-09-24", "period_type": "day"}


class FakeDatastore:
    def __init__(self, frame):
        self.frame = frame

    def filter(self, **_kwargs):
        return self.frame

    def get_hostnames(self):
        return ["test"]

    def get_partitions(self, _host):
        return ["cpu"]

    def get_accounts(self, _host):
        return ["acc"]

    def get_users(self, _host):
        return ["u"]

    def get_qos(self, _host):
        return ["normal"]

    def get_states(self, _host):
        return ["COMPLETED"]

    def get_min_max_dates(self, _host):
        return ("2026-09-19", "2026-09-24")


@pytest.fixture
def client_as(monkeypatch):
    monkeypatch.setenv("ENABLE_SAML", "true")
    settings = get_settings()
    monkeypatch.setattr(settings, "superadmin_emails", "")
    monkeypatch.setattr(settings, "admin_emails", "boss@example.org:superadmin,analyst@example.org:admin")
    datastore = FakeDatastore(jobs_on(["2026-09-20 10:00", "2026-09-23 10:00"]))
    monkeypatch.setattr(charts_api, "get_datastore", lambda: datastore)
    monkeypatch.setattr(dashboard_api, "get_datastore", lambda: datastore)
    monkeypatch.setattr(charts_api, "get_cluster_config", NoNodes)
    monkeypatch.setattr(charts_api, "_chart_cache", {})

    def build(user):
        app = FastAPI()
        app.include_router(dashboard_api.router, prefix="/api/dashboard")
        app.include_router(charts_api.router, prefix="/api/dashboard")
        app.dependency_overrides[get_current_user_saml] = lambda: user
        return TestClient(app)

    return build


@pytest.mark.parametrize("endpoint", ["/api/dashboard/charts", "/api/dashboard/filter"])
@pytest.mark.parametrize("per_user", [{"color_by": "User"}, {"users": ["u"]}], ids=["colour-by-user", "user-filter"])
def test_a_user_is_refused_per_user_requests(client_as, endpoint, per_user):
    response = client_as(USER).post(endpoint, json=RANGE | per_user)

    assert response.status_code == 403, response.text


def test_a_user_gets_no_usernames_in_the_metadata(client_as):
    metadata = client_as(USER).get("/api/dashboard/metadata").json()

    assert metadata["users"] == {"test": []}
    assert metadata["accounts"] == {"test": ["acc"]}


def test_a_user_gets_filtered_rows_without_the_user_column(client_as):
    response = client_as(USER).post("/api/dashboard/filter", json=RANGE)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["data"]
    assert all("User" not in row for row in body["data"])
    assert body["total_users"] == 1


def test_a_cached_admin_chart_is_not_served_to_a_user(client_as):
    assert client_as(ADMIN).post("/api/dashboard/charts", json=RANGE | {"color_by": "User"}).status_code == 200

    assert client_as(USER).post("/api/dashboard/charts", json=RANGE | {"color_by": "User"}).status_code == 403


@pytest.mark.parametrize("user", [ADMIN, SUPERADMIN], ids=["admin", "superadmin"])
def test_admins_get_per_user_data(client_as, user):
    client = client_as(user)

    assert client.get("/api/dashboard/metadata").json()["users"] == {"test": ["u"]}
    assert client.post("/api/dashboard/charts", json=RANGE | {"color_by": "User", "users": ["u"]}).status_code == 200
    rows = client.post("/api/dashboard/filter", json=RANGE | {"users": ["u"]}).json()["data"]
    assert all(row["User"] == "u" for row in rows)


def test_without_saml_the_anonymous_visitor_gets_per_user_data(client_as, monkeypatch):
    monkeypatch.setenv("ENABLE_SAML", "false")

    client = client_as({"username": "anonymous", "attributes": {}})

    assert client.get("/api/dashboard/metadata").json()["users"] == {"test": ["u"]}
    assert client.post("/api/dashboard/charts", json=RANGE | {"color_by": "User"}).status_code == 200
