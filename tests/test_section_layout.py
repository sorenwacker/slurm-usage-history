"""Every dashboard section opens with the same row (docs/user-guide/dashboard.md, Layout)."""

import re
from pathlib import Path

SECTIONS = Path(__file__).parents[1] / "frontend" / "src" / "components" / "charts" / "sections"
CHARTS = SECTIONS.parent


def test_jobs_and_resource_sections_use_the_shared_row():
    jobs = (SECTIONS / "UsersJobsSection.tsx").read_text()
    resources = (SECTIONS / "ResourceSection.tsx").read_text()

    assert 'className="section-top-row"' in jobs
    assert 'className="section-top-row"' in resources
    assert "resource-top-row" not in resources


def test_no_per_job_chart_has_a_row_of_its_own():
    jobs = (SECTIONS / "UsersJobsSection.tsx").read_text()

    assert 'className="chart-row full-width"' not in jobs


def test_stacked_charts_put_the_legend_above_the_plot():
    stacked = (CHARTS / "StackedPercentageChart.tsx").read_text()
    legend = re.search(r"legend: \{(.*?)\}", stacked, re.DOTALL)

    assert legend is not None
    assert "yanchor: 'bottom'" in legend.group(1)
    assert re.search(r"\by: 1(\.\d+)?,", legend.group(1))
