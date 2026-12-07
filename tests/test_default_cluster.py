"""The dashboard opens on the default cluster a superadmin set, as long as that cluster is shown."""

import pytest
from backend.app.api import admin
from backend.app.api import dashboard as dashboard_api
from backend.app.core.admin_auth import get_current_superadmin
from backend.app.core.saml_auth import get_current_user_saml
from backend.app.db import clusters
from fastapi import FastAPI
from fastapi.testclient import TestClient


@pytest.fixture
def db(isolated_cluster_db):
    return clusters.get_cluster_db()


def test_the_default_cluster_is_stored(db):
    cluster_id = db.create_cluster(name="New")["id"]

    db.set_default_cluster(cluster_id)

    assert db.default_cluster_name() == "New"


def test_an_archived_default_stays_the_default(db):
    cluster_id = db.create_cluster(name="Old")["id"]
    db.set_default_cluster(cluster_id)

    db.archive_cluster(cluster_id)

    assert db.default_cluster_name() == "Old"


def test_an_inactive_default_is_ignored(db):
    cluster_id = db.create_cluster(name="Paused")["id"]
    db.set_default_cluster(cluster_id)

    db.update_cluster(cluster_id, active=False)

    assert db.default_cluster_name() is None


def test_deleting_the_default_cluster_clears_the_default(db):
    cluster_id = db.create_cluster(name="Gone")["id"]
    db.set_default_cluster(cluster_id)

    db.delete_cluster(cluster_id)
    db.create_cluster(name="Gone")

    assert db.default_cluster_name() is None
    assert db.default_cluster_id() is None


def test_an_unknown_cluster_cannot_be_the_default(db):
    assert db.set_default_cluster("no-such-id") is False
    assert db.default_cluster_id() is None


@pytest.fixture
def panel(db):
    app = FastAPI()
    app.include_router(admin.router, prefix="/api/admin")
    app.dependency_overrides[get_current_superadmin] = lambda: "boss@example.org"
    return TestClient(app)


def test_the_cluster_list_names_the_default_set_in_the_panel(db, panel):
    cluster_id = db.create_cluster(name="New")["id"]

    assert panel.put("/api/admin/default-cluster", json={"cluster_id": cluster_id}).status_code == 200
    assert panel.get("/api/admin/clusters").json()["default_cluster_id"] == cluster_id

    assert panel.put("/api/admin/default-cluster", json={"cluster_id": None}).status_code == 200
    assert panel.get("/api/admin/clusters").json()["default_cluster_id"] is None


def test_setting_an_unknown_default_is_refused(panel):
    assert panel.put("/api/admin/default-cluster", json={"cluster_id": "no-such-id"}).status_code == 404


class _Hosts:
    def get_hostnames(self):
        return ["Old", "New"]

    def get_partitions(self, _host):
        return []

    get_accounts = get_users = get_qos = get_states = get_partitions

    def get_min_max_dates(self, _host):
        return ("2026-01-01", "2026-01-31")


def metadata(monkeypatch):
    monkeypatch.setattr(dashboard_api, "get_datastore", _Hosts)
    app = FastAPI()
    app.include_router(dashboard_api.router, prefix="/api/dashboard")
    app.dependency_overrides[get_current_user_saml] = lambda: None
    return TestClient(app).get("/api/dashboard/metadata").json()


def test_the_metadata_names_the_default_cluster(db, monkeypatch):
    db.create_cluster(name="Old")
    db.set_default_cluster(db.create_cluster(name="New")["id"])

    assert metadata(monkeypatch)["default_hostname"] == "New"


def test_the_metadata_has_no_default_when_none_is_set(db, monkeypatch):
    db.create_cluster(name="New")

    assert metadata(monkeypatch)["default_hostname"] is None
