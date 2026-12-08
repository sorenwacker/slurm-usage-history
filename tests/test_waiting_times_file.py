"""The waiting-times CSV names users, so it is private to its owner (docs/getting-started/quickstart.md)."""

import os
import stat

from slurm_usage_history.scripts.waiting_times import SlurmJobMonitor


def test_the_csv_is_created_readable_by_its_owner_only(tmp_path):
    path = tmp_path / "waiting_jobs.csv"
    previous = os.umask(0o022)
    try:
        SlurmJobMonitor(csv_file=str(path))
    finally:
        os.umask(previous)

    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert path.read_text().startswith("JobID,TaskIndex,Username")


def test_an_existing_csv_is_kept(tmp_path):
    path = tmp_path / "waiting_jobs.csv"
    path.write_text("JobID,TaskIndex,Username,WaitingTime [s]\n1,0,someone,5\n")

    SlurmJobMonitor(csv_file=str(path))

    assert path.read_text().count("\n") == 2
