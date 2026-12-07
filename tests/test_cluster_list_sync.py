"""The cluster list reports each cluster's last configuration sync, so the panel can warn when it is old."""

import yaml
from backend.app.api import admin
from backend.app.core.admin_auth import get_current_superadmin
from backend.app.db import clusters
from fastapi import FastAPI
from fastapi.testclient import TestClient


class _Config:
    def __init__(self, path):
        self.config_path = path


def test_the_cluster_list_carries_the_last_config_sync(isolated_cluster_db, tmp_path, monkeypatch):
    db = clusters.get_cluster_db()
    db.create_cluster(name="Synced")
    db.create_cluster(name="Never")
    config = tmp_path / "clusters.yaml"
    synced = {"metadata": {"last_hardware_sync": "2026-08-28T12:52:49+00:00"}}
    config.write_text(yaml.dump({"clusters": {"Synced": synced}}))
    monkeypatch.setattr(admin, "get_cluster_config", lambda: _Config(config))
    app = FastAPI()
    app.include_router(admin.router, prefix="/api/admin")
    app.dependency_overrides[get_current_superadmin] = lambda: "boss@example.org"

    listed = {c["name"]: c["last_config_sync"] for c in TestClient(app).get("/api/admin/clusters").json()["clusters"]}

    assert listed["Synced"].startswith("2026-08-28T12:52:49")
    assert listed["Never"] is None
