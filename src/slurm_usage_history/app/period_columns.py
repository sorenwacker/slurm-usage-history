"""Period columns of the job history, labelled like the chart period axis.

Days are normalized timestamps, weeks the Monday as ``YYYY-MM-DD``, months ``YYYY-MM`` and years integers
(``backend.app.services.charts.period_axis``). Upload writes them; reading stored data derives them again from
the job times, replacing labels older writers stored (timestamps, weeks not starting on Monday), so both paths
give the same labels.
"""

import pandas as pd


def add_period_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Set ``<Submit|Start>Day``, ``YearWeek``, ``YearMonth`` and ``Year`` from the Submit and Start times.

    Existing columns are replaced, so labels stored in another format never reach the period axis.
    Vectorized, so jobs that never started keep NaT instead of raising.
    """
    for source in ("Submit", "Start"):
        if source not in df.columns:
            continue
        times = pd.to_datetime(df[source])
        df[f"{source}Day"] = times.dt.normalize()
        df[f"{source}YearMonth"] = times.dt.to_period("M").astype(str).where(times.notna())
        df[f"{source}YearWeek"] = times.dt.to_period("W").dt.start_time.dt.strftime("%Y-%m-%d")
        df[f"{source}Year"] = times.dt.year
    return df
