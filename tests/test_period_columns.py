"""Period columns have the labels of the period axis, whether written at upload or derived when reading old data."""

from pathlib import Path

import pandas as pd
import pytest
from backend.app.services.charts.period_axis import period_axis

from slurm_usage_history.app.duckdb_datastore import DuckDBDataStore, Singleton
from slurm_usage_history.app.period_columns import add_period_columns

JOBS = pd.DataFrame(
    {
        "JobID": ["1"],
        "Submit": pd.to_datetime(["2024-06-04T09:00:00"]),
        "Start": pd.to_datetime(["2024-06-04T10:00:00"]),
        "End": pd.to_datetime(["2024-06-04T12:00:00"]),
    }
)
DAY = (pd.Timestamp("2024-06-04"), pd.Timestamp("2024-06-05"))


@pytest.mark.parametrize(
    ("period", "column"),
    [("day", "StartDay"), ("week", "StartYearWeek"), ("month", "StartYearMonth"), ("year", "StartYear")],
)
def test_the_columns_carry_the_axis_labels(period, column):
    labelled = add_period_columns(JOBS.copy())

    assert labelled[column].iloc[0] == period_axis(period, *DAY)[0]


def test_data_without_period_columns_gets_the_same_labels_when_read(tmp_path):
    data_dir = tmp_path / "Demo" / "data"
    data_dir.mkdir(parents=True)
    JOBS.to_parquet(data_dir / "jobs_2024.parquet")
    Singleton._instances = {}
    try:
        df = DuckDBDataStore(str(tmp_path)).filter("Demo", format_accounts=False)
    finally:
        Singleton._instances = {}

    for period, column in (("week", "StartYearWeek"), ("month", "StartYearMonth"), ("year", "StartYear")):
        assert df[column].iloc[0] == period_axis(period, *DAY)[0], column


def test_upload_uses_the_shared_derivation():
    source = (Path(__file__).parents[1] / "backend" / "app" / "api" / "data.py").read_text()

    assert "add_period_columns(" in source
    assert ".to_period(" not in source


def test_data_stored_with_other_period_labels_gets_the_axis_labels_when_read(tmp_path):
    # Older writers stored weeks and months as timestamps, weeks not always on the Monday
    stored = JOBS.assign(
        StartYearWeek=pd.to_datetime(["2024-06-04"]),
        StartYearMonth=pd.to_datetime(["2024-06-01"]),
        SubmitYearWeek=pd.to_datetime(["2024-06-04"]),
        SubmitYearMonth=pd.to_datetime(["2024-06-01"]),
    )
    data_dir = tmp_path / "Demo" / "data"
    data_dir.mkdir(parents=True)
    stored.to_parquet(data_dir / "jobs_2024.parquet")
    Singleton._instances = {}
    try:
        df = DuckDBDataStore(str(tmp_path)).filter("Demo", format_accounts=False)
    finally:
        Singleton._instances = {}

    for period, column in (("week", "StartYearWeek"), ("month", "StartYearMonth"), ("week", "SubmitYearWeek")):
        assert df[column].iloc[0] == period_axis(period, *DAY)[0], column
