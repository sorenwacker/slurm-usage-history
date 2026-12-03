"""DuckDB loads extensions from its extension directory; no other local user may be able to create that directory."""

import os
import stat
from pathlib import Path

import pytest

from slurm_usage_history.app.duckdb_datastore import DuckDBDataStore, Singleton


@pytest.fixture(autouse=True)
def reset_datastore_singleton():
    Singleton._instances = {}


def extension_directory(tmp_path):
    conn = DuckDBDataStore(str(tmp_path))._get_connection()
    return Path(conn.execute("SELECT current_setting('extension_directory')").fetchone()[0])


def test_extension_directory_is_not_a_predictable_shared_path(tmp_path):
    # /tmp/.duckdb-<pid> could be created in advance by another user, who then controls the extensions loaded
    assert extension_directory(tmp_path) != Path(f"/tmp/.duckdb-{os.getpid()}")  # noqa: S108 - the old path


def test_extension_directory_is_private_to_the_server_user(tmp_path):
    info = extension_directory(tmp_path).stat()
    assert stat.S_IMODE(info.st_mode) == 0o700
    assert info.st_uid == os.getuid()
