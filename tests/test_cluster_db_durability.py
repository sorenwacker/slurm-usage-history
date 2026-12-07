"""clusters.json holds every agent's key hash and the admin list: it must survive crashes, races and corruption."""

import json
import os
import stat
import threading
from pathlib import Path

import pytest
import yaml
from backend.app.core.config import get_settings
from backend.app.db import clusters
from backend.app.db.clusters import ClusterDB, ClusterDBError

ROOT = Path(__file__).parents[1]


@pytest.fixture
def settings_env(monkeypatch):
    def apply(**env):
        for key, value in env.items():
            monkeypatch.setenv(key, value)
        get_settings.cache_clear()
        monkeypatch.setattr(clusters, "_cluster_db", None)

    return apply


def test_unparsable_database_raises_and_is_left_unchanged(tmp_path):
    path = tmp_path / "clusters.json"
    path.write_text('{"clusters": {"id1": {"name": "A", "api_key_hash": "ab')  # truncated by a crash

    with pytest.raises(ClusterDBError, match=str(path)):
        ClusterDB(str(path))

    assert path.read_text() == '{"clusters": {"id1": {"name": "A", "api_key_hash": "ab'


def test_failed_write_leaves_the_previous_database_intact(tmp_path, monkeypatch):
    path = tmp_path / "clusters.json"
    db = ClusterDB(str(path))
    db.create_cluster(name="A")
    before = path.read_text()

    def crash(obj, fp, **kwargs):
        fp.write('{"clusters": {')
        msg = "disk full"
        raise OSError(msg)

    monkeypatch.setattr("slurm_usage_history.private_file.json.dump", crash)
    with pytest.raises(OSError, match="disk full"):
        db.create_cluster(name="B")

    assert path.read_text() == before
    assert [p.name for p in tmp_path.iterdir() if p.name.startswith(".clusters.json.")] == []


def test_database_file_is_private(tmp_path):
    path = tmp_path / "clusters.json"
    path.write_text(json.dumps({"clusters": {}, "stats": {}}))
    path.chmod(0o644)  # as written by earlier versions
    old_umask = os.umask(0)
    try:
        ClusterDB(str(path)).create_cluster(name="A")
    finally:
        os.umask(old_umask)

    assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_concurrent_writers_lose_no_update(tmp_path):
    # Gunicorn workers are separate processes with separate file handles; separate ClusterDB objects model that
    path = tmp_path / "clusters.json"
    ClusterDB(str(path)).create_cluster(name="A")

    def submit():
        db = ClusterDB(str(path))
        for _ in range(40):
            db.update_submission_stats("A", 1)

    threads = [threading.Thread(target=submit) for _ in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert ClusterDB(str(path)).get_cluster_by_name("A")["total_jobs_submitted"] == 240


def test_cluster_db_path_setting_is_used(tmp_path, settings_env):
    settings_env(CLUSTER_DB_PATH=str(tmp_path / "keys" / "clusters.json"))
    assert clusters.get_cluster_db().db_path == tmp_path / "keys" / "clusters.json"


def test_default_path_is_in_the_checkout_whatever_the_working_directory(tmp_path, monkeypatch, settings_env):
    monkeypatch.delenv("CLUSTER_DB_PATH", raising=False)
    monkeypatch.chdir(tmp_path)
    settings_env()
    assert clusters.default_cluster_db_path() == ROOT / "data" / "clusters.json"


def test_admin_emails_are_stored_in_the_configured_database(tmp_path, monkeypatch, settings_env):
    monkeypatch.chdir(tmp_path)  # the old code read data/clusters.json relative to the working directory
    settings_env(CLUSTER_DB_PATH=str(tmp_path / "elsewhere" / "clusters.json"), ADMIN_EMAILS="", SUPERADMIN_EMAILS="")

    clusters.get_cluster_db().set_admin_emails(["admin@example.org"], ["root@example.org"])

    roles = get_settings().get_admin_email_roles()
    assert roles == {"admin@example.org": "admin", "root@example.org": "superadmin"}
    assert stat.S_IMODE((tmp_path / "elsewhere" / "clusters.json").stat().st_mode) == 0o600


def image_environment() -> dict[str, str]:
    """ENV values of the dashboard image; compose entries override them."""
    text = (ROOT / "docker" / "Dockerfile.backend").read_text().replace("\\\n", " ")
    pairs = [word.split("=", 1) for line in text.splitlines() if line.startswith("ENV ") for word in line.split()[1:]]
    return {key: value.strip('"') for key, value in pairs}


@pytest.mark.parametrize("variable", ["CLUSTER_DB_PATH", "DATA_PATH", "CLUSTER_CONFIG_PATH"])
def test_compose_keeps_the_database_on_the_data_volume(variable):
    service = yaml.safe_load((ROOT / "docker-compose.yml").read_text())["services"]["dashboard"]
    env = {**image_environment(), **dict(item.split("=", 1) for item in service["environment"])}
    mounts = [volume.split(":")[1] for volume in service["volumes"]]
    assert any(Path(env[variable]).is_relative_to(m) for m in mounts)


def test_library_does_not_look_for_the_backend_database():
    # The datastore gets the active clusters injected; probing paths found a different file per deployment
    hits = [p for p in (ROOT / "src").rglob("*.py") if "clusters.json" in p.read_text()]
    assert hits == []
