"""The config admin API must not delete data directories named in the URL."""

import pytest
from backend.app.api import config_admin
from backend.app.core.admin_auth import get_current_superadmin
from backend.app.core.config import get_settings
from fastapi import FastAPI
from fastapi.testclient import TestClient


@pytest.fixture
def data_root(tmp_path, monkeypatch):
    parent = tmp_path / "srv"
    data = parent / "data"
    (data / "CLUSTER" / "data").mkdir(parents=True)
    (parent / "keep.txt").write_text("outside the data directory")
    monkeypatch.setattr(get_settings(), "data_path", str(data))
    monkeypatch.setattr(config_admin, "get_config_path", lambda: tmp_path / "clusters.yaml")
    monkeypatch.setattr(config_admin, "reload_cluster_config", lambda: None)
    return parent, data


class _EmptyClusterDB:
    @staticmethod
    def get_all_clusters():
        return []


class _IdleDatastore:
    @staticmethod
    def check_for_updates():
        return False


@pytest.fixture
def client(monkeypatch):
    import backend.app.datastore_singleton as singleton
    import backend.app.db.clusters as clusters_db

    monkeypatch.setattr(clusters_db, "get_cluster_db", _EmptyClusterDB)
    monkeypatch.setattr(singleton, "get_datastore", _IdleDatastore)
    app = FastAPI()
    app.include_router(config_admin.router, prefix="/api/admin")
    app.dependency_overrides[get_current_superadmin] = lambda: "admin"
    return TestClient(app)


@pytest.mark.parametrize("name", ["%2E", "%2E%2E", "CLUSTER"])
def test_cleanup_route_does_not_delete_directories(client, data_root, name):
    parent, data = data_root

    response = client.delete(f"/api/admin/config/{name}/cleanup")

    assert response.status_code in (404, 405)
    assert (data / "CLUSTER" / "data").is_dir()
    assert (parent / "keep.txt").is_file()
