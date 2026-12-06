"""Every upload needs a per-cluster key: keys from the old API_KEYS setting are never accepted."""

import asyncio
from pathlib import Path

import pytest
from backend.app.core import auth
from backend.app.core.config import Settings
from fastapi import HTTPException

ROOT = Path(__file__).resolve().parents[1]


class OneClusterDB:
    @staticmethod
    def verify_api_key(_key):
        return None

    @staticmethod
    def has_active_api_keys():
        return True


def test_settings_have_no_legacy_api_keys():
    assert "api_keys" not in Settings.model_fields


def test_a_key_from_api_keys_is_refused(monkeypatch):
    monkeypatch.setenv("API_KEYS", "legacy-example-key")
    monkeypatch.setattr(auth, "settings", Settings(), raising=False)
    monkeypatch.setattr(auth, "get_cluster_db", OneClusterDB)

    with pytest.raises(HTTPException) as refused:
        asyncio.run(auth.verify_api_key("legacy-example-key"))

    assert refused.value.status_code == 401


@pytest.mark.parametrize("path", [".env.example", "docker-compose.yml", "docs/user-guide/configuration.md"])
def test_no_example_or_deployment_file_sets_api_keys(path):
    assert "API_KEYS" not in (ROOT / path).read_text()
