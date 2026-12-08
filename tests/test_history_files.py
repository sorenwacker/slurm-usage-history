"""A cluster-year of job history is merged, never overwritten: an unreadable file stays as it is."""

import threading
from pathlib import Path

import pandas as pd
import pytest
from backend.app.api import data as data_api

from slurm_usage_history import history_files
from slurm_usage_history.history_files import HistoryFileError, merge_into_year_file
from tests.test_ingest_hostname import JOB, files_under, make_client


def jobs(*ids, state="COMPLETED"):
    return pd.DataFrame({"JobID": list(ids), "State": [state] * len(ids)})


def test_new_jobs_are_merged_and_a_resent_job_replaces_its_old_record(tmp_path):
    year_file = tmp_path / "jobs_2026.parquet"
    merge_into_year_file(year_file, jobs("1", "2", state="RUNNING"))
    merge_into_year_file(year_file, jobs("2", "3"))

    merged = pd.read_parquet(year_file).set_index("JobID")["State"].to_dict()
    assert merged == {"1": "RUNNING", "2": "COMPLETED", "3": "COMPLETED"}


def test_an_unreadable_year_file_is_left_unchanged(tmp_path):
    year_file = tmp_path / "jobs_2026.parquet"
    year_file.write_bytes(b"PAR1 truncated")

    with pytest.raises(HistoryFileError, match=r"jobs_2026\.parquet"):
        merge_into_year_file(year_file, jobs("1"))

    assert year_file.read_bytes() == b"PAR1 truncated"


def test_a_failed_write_leaves_the_previous_file_and_no_partial_parquet(tmp_path, monkeypatch):
    year_file = tmp_path / "jobs_2026.parquet"
    merge_into_year_file(year_file, jobs("1"))
    before = year_file.read_bytes()

    def crash(self, path, **kwargs):
        with open(path, "wb") as f:
            f.write(b"PAR1 partial")
        msg = "disk full"
        raise OSError(msg)

    monkeypatch.setattr(pd.DataFrame, "to_parquet", crash)
    with pytest.raises(OSError, match="disk full"):
        merge_into_year_file(year_file, jobs("2"))

    assert year_file.read_bytes() == before
    assert sorted(p.name for p in tmp_path.iterdir()) == ["jobs_2026.parquet"]


def test_concurrent_merges_lose_no_jobs(tmp_path):
    year_file = tmp_path / "jobs_2026.parquet"

    def upload(worker):
        for batch in range(5):
            merge_into_year_file(year_file, jobs(*(f"{worker}-{batch}-{i}" for i in range(3))))

    threads = [threading.Thread(target=upload, args=(w,)) for w in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert len(pd.read_parquet(year_file)) == 6 * 5 * 3


def test_ingest_refuses_to_overwrite_an_unreadable_year_file(tmp_path, monkeypatch):
    client, db = make_client(tmp_path, monkeypatch, "DAIC")
    year_file = tmp_path / "DAIC" / "data" / "jobs_2026.parquet"
    year_file.parent.mkdir(parents=True)
    year_file.write_bytes(b"PAR1 truncated")

    response = client.post("/api/data/ingest", json={"hostname": "DAIC", "jobs": [JOB]})

    assert response.status_code == 500
    assert year_file.read_bytes() == b"PAR1 truncated"
    assert files_under(tmp_path) == ["DAIC/data/jobs_2026.parquet"]
    assert db.calls == []


def test_ingest_uses_the_shared_merge(monkeypatch):
    # One implementation for ingest and maintenance scripts; a copy in the backend would drift
    assert data_api.merge_into_year_file is history_files.merge_into_year_file


def test_no_script_deletes_history_files_by_age():
    # scripts/cleanup_old_data.py unlinked every parquet file older than N months; with one file per year that
    # deleted whole years, and all of an archived cluster's history, which archiving promises to keep
    scripts = Path(__file__).resolve().parents[1] / "scripts"

    assert not (scripts / "cleanup_old_data.py").exists()
    assert not [p.name for p in scripts.glob("*.py") if ".unlink(" in p.read_text() and "st_mtime" in p.read_text()]
