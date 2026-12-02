"""Deploy keys are stored only as hashes, so reading clusters.json does not yield a usable deploy key."""

import asyncio
import json

from backend.app.api import admin
from backend.app.db.clusters import ClusterDB, hash_api_key


class _NoData:
    @staticmethod
    def get_hostnames():
        return []


def record(path, name="A"):
    return next(c for c in json.loads(path.read_text())["clusters"].values() if c["name"] == name)


def test_generated_deploy_key_is_stored_only_as_a_hash(tmp_path):
    path = tmp_path / "clusters.json"
    db = ClusterDB(str(path))
    created = db.create_cluster(name="A")

    deploy_key = db.generate_deploy_key(created["id"])

    assert deploy_key not in path.read_text()
    assert "deploy_key" not in record(path)
    assert record(path)["deploy_key_hash"] == hash_api_key(deploy_key)


def test_hashed_deploy_key_is_exchanged_once(tmp_path):
    db = ClusterDB(str(tmp_path / "clusters.json"))
    created = db.create_cluster(name="A")
    deploy_key = db.generate_deploy_key(created["id"])

    assert db.exchange_deploy_key("deploy_wrong") is None
    assert db.exchange_deploy_key(deploy_key)["cluster_name"] == "A"
    assert db.exchange_deploy_key(deploy_key) is None


def test_plaintext_deploy_key_from_an_earlier_version_is_hashed_at_startup(tmp_path):
    path = tmp_path / "clusters.json"
    legacy = {
        "id": "id1",
        "name": "A",
        "api_key_hash": hash_api_key("api"),
        "active": True,
        "deploy_key": "deploy_legacy",
        "deploy_key_used": False,
        "deploy_key_expires_at": "2999-01-01T00:00:00",
    }
    path.write_text(json.dumps({"clusters": {"id1": legacy}, "stats": {}}))

    db = ClusterDB(str(path))

    assert "deploy_legacy" not in path.read_text()
    assert record(path)["deploy_key_hash"] == hash_api_key("deploy_legacy")
    assert db.exchange_deploy_key("deploy_legacy")["cluster_name"] == "A"


def test_deploy_key_status_reports_a_hashed_key_as_valid(tmp_path, monkeypatch):
    db = ClusterDB(str(tmp_path / "clusters.json"))
    created = db.create_cluster(name="A")
    db.generate_deploy_key(created["id"])
    monkeypatch.setattr(admin, "get_cluster_db", lambda: db)

    status = asyncio.run(admin.get_deploy_key_status(created["id"], _admin="admin"))

    assert status["deploy_key_exists"] is True
    assert status["is_valid"] is True


def test_application_startup_hashes_plaintext_deploy_keys(tmp_path, monkeypatch):
    # The docs promise the migration at startup, not at the first admin or agent request
    from backend.app import datastore_singleton, main
    from backend.app.db import clusters

    monkeypatch.chdir(tmp_path)
    path = tmp_path / "data" / "clusters.json"
    path.parent.mkdir()
    path.write_text(
        json.dumps({"clusters": {"id1": {"id": "id1", "name": "A", "deploy_key": "deploy_legacy"}}, "stats": {}})
    )
    monkeypatch.setattr(clusters, "_cluster_db", None)
    monkeypatch.setattr(datastore_singleton, "get_datastore", _NoData)

    async def start_and_stop():
        async with main.lifespan(main.app):
            pass

    asyncio.run(start_and_stop())

    assert "deploy_legacy" not in path.read_text()
