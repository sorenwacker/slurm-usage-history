"""Every test gets its own cluster database, so no test reads or writes the checkout's data/clusters.json."""

import pytest
from backend.app.core.config import get_settings
from backend.app.db import clusters


@pytest.fixture(autouse=True)
def isolated_cluster_db(tmp_path_factory, monkeypatch):
    path = tmp_path_factory.mktemp("cluster-db") / "clusters.json"
    monkeypatch.setenv("CLUSTER_DB_PATH", str(path))
    monkeypatch.setattr(clusters, "_cluster_db", None)
    get_settings.cache_clear()
    yield path
    get_settings.cache_clear()
