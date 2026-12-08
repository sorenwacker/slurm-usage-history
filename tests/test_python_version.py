"""CI, the GitLab mirror and the images run the Python the production deployment runs."""

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).parents[1]
RUNTIME = "3.12"


def test_github_ci_runs_the_runtime_python():
    workflow = (ROOT / ".github" / "workflows" / "tests.yml").read_text()
    versions = set(re.findall(r"python-version: '([0-9.]+)'", workflow))

    assert versions == {RUNTIME}


def test_gitlab_ci_runs_the_runtime_python_and_node_22():
    jobs = {
        name: job
        for name, job in yaml.safe_load((ROOT / ".gitlab-ci.yml").read_text()).items()
        if isinstance(job, dict) and "image" in job
    }
    # Images are pinned by digest: python:3.12-slim@sha256:..., node:22-alpine@sha256:...
    tags = {job["image"].split("@")[0] for job in jobs.values()}
    pythons = {tag.split(":")[1].removesuffix("-slim") for tag in tags if tag.startswith("python:")}
    nodes = {tag.split(":")[1].removesuffix("-alpine") for tag in tags if tag.startswith("node:")}

    assert pythons == {RUNTIME}
    assert nodes == {"22"}


def test_the_images_run_the_runtime_python():
    for name in ("Dockerfile.backend", "Dockerfile.backend.dev"):
        text = (ROOT / "docker" / name).read_text()
        assert re.findall(r"^FROM python:([0-9.]+)-slim@", text, re.M) == [RUNTIME], name
        assert "python3.11" not in text, name


def test_the_supported_range_includes_the_runtime():
    assert f"Programming Language :: Python :: {RUNTIME}" in (ROOT / "pyproject.toml").read_text()
