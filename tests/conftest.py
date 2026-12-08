"""Every test gets its own cluster database and cluster config, so no test reads or writes the checkout's files.

Without this, a test that reaches a config-writing admin route writes backend/config/clusters.yaml.
"""

import pytest
from backend.app import config as cluster_config
from backend.app.core.config import get_settings
from backend.app.db import clusters


@pytest.fixture(autouse=True)
def isolated_cluster_db(tmp_path_factory, monkeypatch):
    path = tmp_path_factory.mktemp("cluster-db") / "clusters.json"
    monkeypatch.setenv("CLUSTER_DB_PATH", str(path))
    monkeypatch.setattr(clusters, "_cluster_db", None)
    monkeypatch.setenv("CLUSTER_CONFIG_PATH", str(path.with_name("clusters.yaml")))
    monkeypatch.setattr(cluster_config, "_cluster_config", None)
    get_settings.cache_clear()
    yield path
    get_settings.cache_clear()
