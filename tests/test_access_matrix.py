"""Every user sees only what their role allows (docs/user-guide/configuration.md, Roles and access).

The test signs in the way the dashboard does (a SAML session cookie, the admin cookie, an agent key) and sends
every route of the application a request as each role. A route missing from ACCESS fails the inventory test,
so a new route cannot ship without a decided access class.
"""

import json
from pathlib import Path

import pytest
from backend.app import datastore_singleton
from backend.app.api import charts as charts_api
from backend.app.core import admin_auth
from backend.app.core.config import get_settings
from backend.app.core.saml_auth import create_session_token
from backend.app.db.clusters import get_cluster_db
from backend.app.main import app
from fastapi.testclient import TestClient

from slurm_usage_history.app.duckdb_datastore import DuckDBDataStore, Singleton
from tests.test_admin_roles import api_routes
from tests.test_charts_empty_periods import jobs_on

PUBLIC, SESSION, TOKEN_ISSUER, SUPERADMIN, AGENT, DEPLOY_KEY = (
    "public",
    "session",
    "token issuer",
    "superadmin",
    "agent",
    "deploy key",
)
# The frontend files exist only when the frontend is built
FRONTEND = {("GET", "/"), ("GET", "/REIT_logo.png"), ("GET", "/vite.svg"), ("GET", "/{full_path:path}")}
ACCESS = {
    **dict.fromkeys(FRONTEND, PUBLIC),
    ("GET", "/api"): PUBLIC,
    ("GET", "/api/dashboard/health"): PUBLIC,
    ("GET", "/api/dashboard/version"): PUBLIC,
    ("GET", "/saml/login"): PUBLIC,
    ("POST", "/saml/acs"): PUBLIC,
    ("GET", "/saml/metadata"): PUBLIC,
    ("GET", "/saml/sls"): PUBLIC,
    ("POST", "/saml/sls"): PUBLIC,
    ("GET", "/saml/logout"): PUBLIC,
    ("GET", "/saml/status"): PUBLIC,
    ("GET", "/saml/me"): SESSION,
    ("GET", "/api/dashboard/metadata"): SESSION,
    ("POST", "/api/dashboard/charts"): SESSION,
    ("GET", "/api/dashboard/stats/{hostname}"): SESSION,
    ("GET", "/api/reports/generate"): SESSION,
    ("GET", "/api/reports/preview"): SESSION,
    ("GET", "/api/reports/available-periods/{hostname}"): SESSION,
    ("GET", "/api/admin/saml-token"): TOKEN_ISSUER,
    ("POST", "/api/data/reload"): SUPERADMIN,
    ("POST", "/api/agent/exchange-deploy-key"): DEPLOY_KEY,
    ("GET", "/api/agent/health"): AGENT,
    ("GET", "/api/agent/list-files"): AGENT,
    ("POST", "/api/agent/upload"): AGENT,
    ("POST", "/api/agent/upload-config"): AGENT,
    ("POST", "/api/data/ingest"): AGENT,
}

USER_MAIL, ADMIN_MAIL, SUPERADMIN_MAIL = "someone@example.org", "analyst@example.org", "boss@example.org"
# A username that must never reach a user: it is searched for in every response body
SECRET_USERNAME = "user-who-must-stay-private"
SHOWN, HIDDEN = "shown-cluster", "hidden-cluster"
RANGE = {"start_date": "2026-09-01", "end_date": "2026-09-30", "period_type": "day"}


def routes() -> list[tuple[str, str]]:
    return [(method, path) for path, route in api_routes(app.routes) for method in sorted(route.methods)]


def access(method: str, path: str) -> str:
    if (method, path) in ACCESS:
        return ACCESS[(method, path)]
    return SUPERADMIN if path.startswith("/api/admin/") else "unclassified"


def concrete(path: str) -> str:
    return path.replace("{hostname}", SHOWN).replace("{full_path:path}", "some/page").replace("{", "").replace("}", "")


ROUTES = routes()
ROUTE_PARAMS = [pytest.param(method, path, id=f"{method} {path}") for method, path in ROUTES]


def test_every_route_has_a_decided_access_class():
    unclassified = [f"{method} {path}" for method, path in ROUTES if access(method, path) == "unclassified"]

    assert unclassified == []
    assert len(ROUTES) > 40


@pytest.fixture
def world(tmp_path, monkeypatch):
    """Two clusters with jobs of SECRET_USERNAME; the hidden one is inactive. Returns the cookies and an agent key."""
    monkeypatch.setenv("ENABLE_SAML", "true")
    monkeypatch.setenv("SECRET_KEY", "test-session-secret-of-at-least-32-bytes")
    settings = get_settings()
    monkeypatch.setattr(settings, "superadmin_emails", SUPERADMIN_MAIL)
    monkeypatch.setattr(settings, "admin_emails", f"{ADMIN_MAIL}:admin")
    monkeypatch.setattr(settings, "data_path", str(tmp_path))

    db = get_cluster_db()
    shown = db.create_cluster(name=SHOWN)
    hidden = db.create_cluster(name=HIDDEN)
    db.update_cluster(hidden["id"], active=False)
    jobs = jobs_on(["2026-09-10 10:00", "2026-09-20 10:00"]).assign(User=SECRET_USERNAME)
    for name in (SHOWN, HIDDEN):
        (tmp_path / name / "data").mkdir(parents=True)
        jobs.to_parquet(tmp_path / name / "data" / "jobs_2026.parquet")

    Singleton._instances = {}
    store = DuckDBDataStore(str(tmp_path), visible_clusters=db.visible_cluster_names)
    store.load_data()
    monkeypatch.setattr(datastore_singleton, "_datastore", store)
    monkeypatch.setattr(charts_api, "_chart_cache", {})

    def session(mail: str) -> dict[str, str]:
        token = create_session_token({"username": mail.split("@", maxsplit=1)[0], "attributes": {"mail": [mail]}})
        return {"session_token": token}

    def admin_cookie(mail: str) -> dict[str, str]:
        return {"admin_session": admin_auth.create_access_token({"sub": mail})}

    yield {
        "none": {},
        "user": session(USER_MAIL),
        "admin": session(ADMIN_MAIL) | admin_cookie(ADMIN_MAIL),
        "superadmin": session(SUPERADMIN_MAIL) | admin_cookie(SUPERADMIN_MAIL),
        "agent key": shown["api_key"],
    }
    Singleton._instances = {}


def request(method: str, path: str, cookies: dict[str, str] | None = None, headers: dict[str, str] | None = None):
    # Server errors come back as responses: the SAML flow has no IdP settings here, and only refusals matter
    client = TestClient(app, base_url="https://testserver", cookies=cookies or {}, raise_server_exceptions=False)
    params = {"hostname": SHOWN, "year": 2026, "month": 9} if path.startswith("/api/reports") else None
    body = {"hostname": SHOWN, **RANGE} if method in ("POST", "PUT", "PATCH") else None
    return client.request(method, concrete(path), headers=headers, json=body, params=params, follow_redirects=False)


@pytest.mark.parametrize(("method", "path"), ROUTE_PARAMS)
def test_without_credentials_only_public_routes_answer(world, method, path):
    response = request(method, path)

    kind = access(method, path)
    if kind == PUBLIC:
        assert response.status_code not in (401, 403)
    elif kind in (AGENT, DEPLOY_KEY):
        assert response.status_code in (401, 422)
    else:
        assert response.status_code == 401, response.text


@pytest.mark.parametrize(("method", "path"), ROUTE_PARAMS)
def test_a_user_reaches_dashboard_data_and_nothing_administrative(world, method, path):
    response = request(method, path, cookies=world["user"])

    kind = access(method, path)
    if kind in (PUBLIC, SESSION):
        assert response.status_code not in (401, 403), response.text
    elif kind == TOKEN_ISSUER:
        assert response.status_code == 403
    elif kind == SUPERADMIN:
        assert response.status_code == 401, response.text
    else:
        assert response.status_code in (401, 422)


@pytest.mark.parametrize(("method", "path"), ROUTE_PARAMS)
def test_an_admin_is_refused_the_admin_panel_and_the_agent_routes(world, method, path):
    response = request(method, path, cookies=world["admin"])

    kind = access(method, path)
    if kind in (TOKEN_ISSUER, SUPERADMIN):
        assert response.status_code == 403, response.text
    elif kind in (AGENT, DEPLOY_KEY):
        assert response.status_code in (401, 422)


@pytest.mark.parametrize(("method", "path"), [p for p in ROUTE_PARAMS if access(*p.values) in (AGENT, DEPLOY_KEY)])
def test_a_superadmin_session_does_not_open_the_agent_routes(world, method, path):
    assert request(method, path, cookies=world["superadmin"]).status_code in (401, 422)


@pytest.mark.parametrize(("method", "path"), [p for p in ROUTE_PARAMS if access(*p.values) in (SESSION, SUPERADMIN)])
def test_an_agent_key_opens_no_dashboard_or_admin_route(world, method, path):
    assert request(method, path, headers={"X-API-Key": world["agent key"]}).status_code == 401


def test_a_superadmin_gets_the_admin_panel(world):
    assert request("GET", "/api/admin/clusters", cookies=world["superadmin"]).status_code == 200
    assert request("GET", "/api/admin/saml-token", cookies=world["superadmin"]).status_code == 200


def test_the_agent_key_opens_the_agent_routes_of_its_own_cluster_only(world):
    key = {"X-API-Key": world["agent key"]}

    assert request("GET", "/api/agent/health", headers=key).status_code == 200
    assert request("GET", "/api/agent/list-files", headers=key).json()["cluster"] == SHOWN
    other = {"hostname": HIDDEN, "jobs": []}
    response = TestClient(app, base_url="https://testserver").post("/api/data/ingest", headers=key, json=other)
    assert response.status_code in (403, 422)


DATA_REQUESTS = [
    ("GET", "/api/dashboard/metadata", {}),
    ("POST", "/api/dashboard/charts", {"json": {"hostname": SHOWN, **RANGE}}),
    ("POST", "/api/dashboard/charts", {"json": {"hostname": SHOWN, **RANGE, "color_by": "Account"}}),
    ("GET", f"/api/dashboard/stats/{SHOWN}", {}),
    ("GET", "/api/reports/generate", {"params": {"hostname": SHOWN, "year": 2026, "month": 9, "format": "json"}}),
    ("GET", "/api/reports/preview", {"params": {"hostname": SHOWN, "year": 2026, "month": 9}}),
    ("GET", f"/api/reports/available-periods/{SHOWN}", {}),
    ("GET", "/saml/me", {}),
]


@pytest.mark.parametrize(
    ("method", "path", "kwargs"), DATA_REQUESTS, ids=[f"{m} {p} {i}" for i, (m, p, _) in enumerate(DATA_REQUESTS)]
)
def test_no_response_to_a_user_names_a_slurm_user(world, method, path, kwargs):
    client = TestClient(app, base_url="https://testserver", cookies=world["user"])

    response = client.request(method, path, **kwargs)

    assert response.status_code == 200, response.text
    assert SECRET_USERNAME not in response.text


@pytest.mark.parametrize("per_user", [{"color_by": "User"}, {"users": [SECRET_USERNAME]}], ids=["colour", "filter"])
def test_a_user_is_refused_charts_by_user(world, per_user):
    client = TestClient(app, base_url="https://testserver", cookies=world["user"])

    assert client.post("/api/dashboard/charts", json={"hostname": SHOWN, **RANGE, **per_user}).status_code == 403


@pytest.mark.parametrize("role", ["admin", "superadmin"])
def test_admins_see_usernames(world, role):
    client = TestClient(app, base_url="https://testserver", cookies=world[role])

    assert SECRET_USERNAME in client.get("/api/dashboard/metadata").text
    assert (
        client.post("/api/dashboard/charts", json={"hostname": SHOWN, **RANGE, "color_by": "User"}).status_code == 200
    )


HIDDEN_REQUESTS = [
    ("POST", "/api/dashboard/charts", {"json": {"hostname": HIDDEN, **RANGE}}),
    ("GET", f"/api/dashboard/stats/{HIDDEN}", {}),
    ("GET", "/api/dashboard/metadata", {"params": {"hostname": HIDDEN}}),
    ("GET", "/api/reports/generate", {"params": {"hostname": HIDDEN, "year": 2026, "month": 9, "format": "json"}}),
    ("GET", "/api/reports/preview", {"params": {"hostname": HIDDEN, "year": 2026, "month": 9}}),
    ("GET", f"/api/reports/available-periods/{HIDDEN}", {}),
]


@pytest.mark.parametrize("role", ["user", "admin", "superadmin"])
@pytest.mark.parametrize(("method", "path", "kwargs"), HIDDEN_REQUESTS, ids=[f"{m} {p}" for m, p, _ in HIDDEN_REQUESTS])
def test_a_hidden_cluster_is_served_to_no_role(world, role, method, path, kwargs):
    client = TestClient(app, base_url="https://testserver", cookies=world[role])

    response = client.request(method, path, **kwargs)

    assert response.status_code == 404, response.text
    assert SECRET_USERNAME not in response.text


@pytest.mark.parametrize("role", ["user", "admin", "superadmin"])
def test_the_cluster_list_names_no_hidden_cluster(world, role):
    client = TestClient(app, base_url="https://testserver", cookies=world[role])

    assert HIDDEN not in client.get("/api/dashboard/metadata").json()["hostnames"]
    assert HIDDEN not in client.get("/api/dashboard/health").text


def test_responses_are_not_json_lists_of_jobs(world):
    # No route returns job records: the largest list in any user response is a chart axis, not rows of jobs
    client = TestClient(app, base_url="https://testserver", cookies=world["superadmin"])
    body = client.post("/api/dashboard/charts", json={"hostname": SHOWN, **RANGE}).json()

    rows = [value for value in body.values() if isinstance(value, list) and value and isinstance(value[0], dict)]
    assert all("JobID" not in row for value in rows for row in value)
    assert "JobID" not in json.dumps(body)


def test_the_documented_table_lists_every_access_class():
    doc = (Path(__file__).parents[1] / "docs" / "user-guide" / "configuration.md").read_text()

    for route in ("/api/dashboard/metadata", "/api/admin/saml-token", "/api/data/reload", "/api/data/ingest"):
        assert route in doc
    assert "tests/test_access_matrix.py" in doc


def test_no_test_writes_the_checkouts_cluster_config():
    from backend.app.config import default_cluster_config_path

    assert Path(__file__).parents[1] not in default_cluster_config_path().parents


def test_only_a_superadmin_can_reload_the_data(world):
    # /api/dashboard/reload-data let every user clear the chart cache and rescan every cluster
    assert request("POST", "/api/dashboard/reload-data", cookies=world["user"]).status_code in (404, 405)
    assert request("POST", "/api/data/reload", cookies=world["user"]).status_code == 401
