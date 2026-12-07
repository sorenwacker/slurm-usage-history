"""An archived cluster has no keys, so nothing can upload to it, and its history stays visible in the dashboard."""

import json
from pathlib import Path

import pytest
from backend.app.api import admin
from backend.app.api import dashboard as dashboard_api
from backend.app.core.admin_auth import get_current_superadmin
from backend.app.core.saml_auth import get_current_user_saml
from backend.app.db import clusters
from backend.app.db.clusters import ClusterArchivedError
from fastapi import FastAPI
from fastapi.testclient import TestClient

from slurm_usage_history.app.duckdb_datastore import DuckDBDataStore, Singleton

KEY_FIELDS = (
    "api_key_hash",
    "api_key_prefix",
    "deploy_key_hash",
    "deploy_key_created",
    "deploy_key_expires_at",
    "deploy_key_used",
    "deploy_key_used_at",
    "deploy_key_used_from_ip",
)


def record(path, name):
    return next(c for c in json.loads(path.read_text())["clusters"].values() if c["name"] == name)


@pytest.fixture
def db(isolated_cluster_db):
    return clusters.get_cluster_db()


def test_archiving_deletes_every_key_so_nothing_can_upload(db, isolated_cluster_db):
    created = db.create_cluster(name="Old")
    deploy_key = db.generate_deploy_key(created["id"])

    db.archive_cluster(created["id"])

    stored = record(isolated_cluster_db, "Old")
    assert [field for field in KEY_FIELDS if field in stored] == []
    assert stored["archived"] is True
    assert stored["active"] is False
    assert db.verify_api_key(created["api_key"]) is None
    assert db.exchange_deploy_key(deploy_key) is None


def test_an_archived_cluster_stays_visible_and_an_inactive_one_is_hidden(db):
    db.create_cluster(name="New")
    db.archive_cluster(db.create_cluster(name="Old")["id"])
    db.update_cluster(db.create_cluster(name="Paused")["id"], active=False)

    assert db.visible_cluster_names() == {"New", "Old"}
    assert db.archived_cluster_names() == {"Old"}


def test_an_archived_cluster_gets_no_new_key(db):
    cluster_id = db.create_cluster(name="Old")["id"]
    db.archive_cluster(cluster_id)

    with pytest.raises(ClusterArchivedError):
        db.rotate_api_key(cluster_id)
    with pytest.raises(ClusterArchivedError):
        db.generate_deploy_key(cluster_id)
    with pytest.raises(ClusterArchivedError):
        db.update_cluster(cluster_id, active=True)


def test_restoring_makes_the_cluster_active_without_a_key(db, isolated_cluster_db):
    created = db.create_cluster(name="Old")
    db.archive_cluster(created["id"])

    db.restore_cluster(created["id"])

    stored = record(isolated_cluster_db, "Old")
    assert stored["active"] is True
    assert stored["archived"] is False
    assert "api_key_hash" not in stored
    assert db.verify_api_key(created["api_key"]) is None
    exchanged = db.exchange_deploy_key(db.generate_deploy_key(created["id"]))
    assert db.verify_api_key(exchanged["api_key"]) == "Old"


class _Reloads:
    def __init__(self):
        self.count = 0

    def load_data(self):
        self.count += 1


@pytest.fixture
def panel(db, monkeypatch):
    datastore = _Reloads()
    monkeypatch.setattr(admin, "get_datastore", lambda: datastore)
    app = FastAPI()
    app.include_router(admin.router, prefix="/api/admin")
    app.dependency_overrides[get_current_superadmin] = lambda: "boss@example.org"
    return TestClient(app), datastore


def test_the_archive_route_archives_and_refreshes_the_cluster_selector(db, panel):
    client, datastore = panel
    cluster_id = db.create_cluster(name="Old")["id"]

    response = client.post(f"/api/admin/clusters/{cluster_id}/archive")

    assert response.status_code == 200
    assert response.json()["archived"] is True
    assert response.json()["active"] is False
    assert response.json()["api_key_prefix"] == ""
    assert datastore.count == 1


def test_the_restore_route_restores_and_refreshes_the_cluster_selector(db, panel):
    client, datastore = panel
    cluster_id = db.create_cluster(name="Old")["id"]
    db.archive_cluster(cluster_id)

    response = client.post(f"/api/admin/clusters/{cluster_id}/restore")

    assert response.status_code == 200
    assert response.json()["archived"] is False
    assert response.json()["active"] is True
    assert datastore.count == 1


def test_activating_or_deactivating_refreshes_the_cluster_selector(db, panel):
    client, datastore = panel
    cluster_id = db.create_cluster(name="Paused")["id"]

    assert client.patch(f"/api/admin/clusters/{cluster_id}", json={"active": False}).status_code == 200
    assert datastore.count == 1


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("post", "/api/admin/clusters/rotate-key", "rotate"),
        ("post", "/api/admin/clusters/{id}/deploy-key", None),
        ("patch", "/api/admin/clusters/{id}", {"active": True}),
        ("post", "/api/admin/clusters/{id}/archive", None),
    ],
)
def test_key_and_status_changes_on_an_archived_cluster_are_refused(db, panel, method, path, body):
    client, _ = panel
    cluster_id = db.create_cluster(name="Old")["id"]
    db.archive_cluster(cluster_id)
    payload = {"cluster_id": cluster_id} if body == "rotate" else body

    response = getattr(client, method)(path.format(id=cluster_id), **({"json": payload} if payload else {}))

    assert response.status_code == 409


def test_restoring_a_cluster_that_is_not_archived_is_refused(db, panel):
    client, _ = panel
    cluster_id = db.create_cluster(name="New")["id"]

    assert client.post(f"/api/admin/clusters/{cluster_id}/restore").status_code == 409


class _Hosts:
    def get_hostnames(self):
        return ["Old", "New"]

    def get_partitions(self, _host):
        return []

    get_accounts = get_users = get_qos = get_states = get_partitions

    def get_min_max_dates(self, _host):
        return ("2026-01-01", "2026-01-31")


def test_the_metadata_lists_archived_clusters_after_the_active_ones(db, monkeypatch):
    db.create_cluster(name="New")
    db.archive_cluster(db.create_cluster(name="Old")["id"])
    monkeypatch.setattr(dashboard_api, "get_datastore", _Hosts)
    app = FastAPI()
    app.include_router(dashboard_api.router, prefix="/api/dashboard")
    app.dependency_overrides[get_current_user_saml] = lambda: None

    metadata = TestClient(app).get("/api/dashboard/metadata").json()

    assert metadata["hostnames"] == ["New", "Old"]
    assert metadata["archived_hostnames"] == ["Old"]


def test_the_datastore_shows_archived_clusters_and_hides_inactive_ones(db, tmp_path):
    for name in ("New", "Old", "Paused"):
        (tmp_path / name / "data").mkdir(parents=True)
    db.create_cluster(name="New")
    db.archive_cluster(db.create_cluster(name="Old")["id"])
    db.update_cluster(db.create_cluster(name="Paused")["id"], active=False)
    Singleton._instances = {}
    try:
        store = DuckDBDataStore(str(tmp_path), visible_clusters=db.visible_cluster_names)
        assert sorted(store.get_hostnames()) == ["New", "Old"]
    finally:
        Singleton._instances = {}


def test_the_dashboard_filters_clusters_by_visibility():
    from backend.app import datastore_singleton

    source = Path(datastore_singleton.__file__).read_text()

    assert "visible_clusters=get_cluster_db().visible_cluster_names" in source
