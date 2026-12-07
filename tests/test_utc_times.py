"""Stored times are timezone-aware UTC, and naive times written by earlier versions are still read as UTC."""

import json
from datetime import UTC, datetime, timedelta

from backend.app.core.clock import parse_utc, utc_now
from backend.app.db.clusters import ClusterDB, hash_api_key


def test_now_is_timezone_aware_utc():
    assert utc_now().utcoffset() == timedelta(0)


def test_a_naive_stored_time_is_read_as_utc():
    assert parse_utc("2026-12-07T12:00:00") == datetime(2026, 12, 7, 12, 0, tzinfo=UTC)
    assert parse_utc("2026-12-07T13:00:00+01:00") == datetime(2026, 12, 7, 12, 0, tzinfo=UTC)


def test_new_records_store_their_offset(tmp_path):
    path = tmp_path / "clusters.json"
    ClusterDB(str(path)).create_cluster(name="A")

    stored = next(iter(json.loads(path.read_text())["clusters"].values()))

    assert stored["created_at"].endswith("+00:00")
    assert stored["api_key_created"].endswith("+00:00")


def legacy_db(path, expires: datetime):
    record = {
        "id": "id1",
        "name": "A",
        "active": True,
        "api_key_hash": hash_api_key("old"),
        "deploy_key_hash": hash_api_key("deploy_legacy"),
        "deploy_key_used": False,
        "deploy_key_expires_at": expires.replace(tzinfo=None).isoformat(),
        "created_at": "2026-01-01T00:00:00",
        "updated_at": "2026-01-01T00:00:00",
        "api_key_created": "2026-01-01T00:00:00",
    }
    path.write_text(json.dumps({"clusters": {"id1": record}, "stats": {}}))
    return ClusterDB(str(path))


def test_an_unexpired_deploy_key_from_an_earlier_version_is_exchanged(tmp_path):
    db = legacy_db(tmp_path / "clusters.json", datetime.now(UTC) + timedelta(days=1))

    assert db.exchange_deploy_key("deploy_legacy")["cluster_name"] == "A"


def test_an_expired_deploy_key_from_an_earlier_version_is_refused(tmp_path):
    db = legacy_db(tmp_path / "clusters.json", datetime.now(UTC) - timedelta(minutes=1))

    assert db.exchange_deploy_key("deploy_legacy") is None
