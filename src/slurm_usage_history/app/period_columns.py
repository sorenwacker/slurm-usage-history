"""Period columns of the job history, labelled like the chart period axis.

Days are normalized timestamps, weeks the Monday as ``YYYY-MM-DD``, months ``YYYY-MM`` and years integers
(``backend.app.services.charts.period_axis``). Upload writes them; reading data stored without them derives
them here as well, so both paths give the same labels.
"""

import pandas as pd


def add_period_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Add ``<Submit|Start>Day``, ``YearWeek``, ``YearMonth`` and ``Year`` columns that are missing.

    Vectorized, so jobs that never started keep NaT instead of raising.
    """
    for source in ("Submit", "Start"):
        if source not in df.columns:
            continue
        times = pd.to_datetime(df[source])
        if f"{source}Day" not in df.columns:
            df[f"{source}Day"] = times.dt.normalize()
        if f"{source}YearMonth" not in df.columns:
            df[f"{source}YearMonth"] = times.dt.to_period("M").astype(str).where(times.notna())
        if f"{source}YearWeek" not in df.columns:
            df[f"{source}YearWeek"] = times.dt.to_period("W").dt.start_time.dt.strftime("%Y-%m-%d")
        if f"{source}Year" not in df.columns:
            df[f"{source}Year"] = times.dt.year
    return df
