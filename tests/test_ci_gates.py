"""The CI pipelines are merge gates and build only what was reviewed.

GitHub: no step passes while failing, actions are immutable, the token reads only. GitLab: images pinned by digest,
tools in exact versions, installs from the lockfile.
"""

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


# The GitLab pipeline publishes the documentation site; it must build only what was reviewed
GITLAB = ROOT / ".gitlab-ci.yml"


def gitlab_jobs():
    pipeline = load(GITLAB)
    return {name: job for name, job in pipeline.items() if isinstance(job, dict) and "script" in job}


def gitlab_commands(job):
    return [str(c) for key in ("before_script", "script") for c in job.get(key, [])]


def test_every_gitlab_image_is_pinned_by_digest():
    unpinned = {
        name: job.get("image") for name, job in gitlab_jobs().items() if "@sha256:" not in str(job.get("image"))
    }

    assert unpinned == {}


def test_gitlab_installs_only_exact_versions_and_the_lockfile():
    loose = [
        f"{name}: {command}"
        for name, job in gitlab_jobs().items()
        for command in gitlab_commands(job)
        if re.search(r"pip install (?![\w.-]+==)", command)
        or (re.search(r"\buv sync\b", command) and "--frozen" not in command)
        or re.search(r"\buvx (?![\w.-]+@)", command)
    ]

    assert loose == []


def test_the_pages_job_builds_the_docs_from_the_lockfile():
    pages = gitlab_jobs()["pages"]
    commands = " ".join(gitlab_commands(pages))

    assert "uv sync --frozen" in commands
    assert "mkdocs build --strict" in commands


def test_no_unused_gitlab_pipeline_files_remain():
    assert not (ROOT / ".gitlab" / "workflows").exists()
