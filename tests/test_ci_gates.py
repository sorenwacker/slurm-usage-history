"""The GitHub workflows are merge gates: no step passes while failing, actions are immutable, the token reads only."""

import re
import tomllib
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).parents[1]
WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.yml"))
FULL_SHA = re.compile(r"^[^@\s]+@[0-9a-f]{40}$")


def load(path):
    return yaml.safe_load(path.read_text())


def steps(workflow):
    for job in workflow["jobs"].values():
        yield from job.get("steps", [])


def all_commands():
    return "\n".join(step.get("run", "") for path in WORKFLOWS for step in steps(load(path)))


def test_workflows_exist():
    assert WORKFLOWS


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda p: p.name)
def test_no_job_or_step_continues_on_error(path):
    workflow = load(path)
    for name, job in workflow["jobs"].items():
        assert "continue-on-error" not in job, name
    for step in steps(workflow):
        assert "continue-on-error" not in step, step.get("name")


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda p: p.name)
def test_actions_are_pinned_to_a_commit(path):
    for step in steps(load(path)):
        if "uses" in step:
            assert FULL_SHA.match(step["uses"]), step["uses"]


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda p: p.name)
def test_token_is_read_only(path):
    workflow = load(path)
    assert workflow.get("permissions") == {"contents": "read"}
    for name, job in workflow["jobs"].items():
        assert job.get("permissions", {"contents": "read"}) == {"contents": "read"}, name


@pytest.mark.parametrize(
    "command",
    [
        "pytest",
        "ruff check",
        "ruff format --check",
        "mypy",
        "vulture",
        "npm run build",
        "eslint",
        "vitest",
        "mkdocs build",
        "gitleaks dir",
        "gitleaks git",
        "pip-audit",
        "npm audit --omit=dev",
        "scripts/audit_dependencies.py",
    ],
)
def test_documented_gate_runs(command):
    assert command in all_commands()


def test_pre_commit_ruff_matches_the_locked_ruff():
    # CI runs the locked ruff; a different pre-commit ruff passes commits that CI then rejects, or the reverse
    lock = tomllib.loads((ROOT / "uv.lock").read_text())
    locked = next(p["version"] for p in lock["package"] if p["name"] == "ruff")
    hooks = yaml.safe_load((ROOT / ".pre-commit-config.yaml").read_text())["repos"]
    pinned = next(r["rev"] for r in hooks if r["repo"].endswith("/ruff-pre-commit"))
    assert pinned == f"v{locked}"


def test_pre_commit_gitleaks_matches_the_ci_gitleaks():
    hooks = yaml.safe_load((ROOT / ".pre-commit-config.yaml").read_text())["repos"]
    pinned = next(r["rev"] for r in hooks if r["repo"].endswith("/gitleaks"))
    ci_versions = [
        job.get("env", {}).get("GITLEAKS_VERSION") for path in WORKFLOWS for job in load(path)["jobs"].values()
    ]
    assert f"v{next(v for v in ci_versions if v)}" == pinned


def test_dependency_audit_gates_release_pull_requests():
    jobs = {job.get("name"): job for path in WORKFLOWS for job in load(path)["jobs"].values()}
    assert jobs["Dependency Audit"]["if"] == "startsWith(github.head_ref, 'release/')"
