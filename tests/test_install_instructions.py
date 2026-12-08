"""Install instructions name this project's source, never the PyPI name "slurm-dashboard".

On PyPI, "slurm-dashboard" belongs to another project (andropar/slurmboard), so a bare `pip install slurm-dashboard`
installs that software instead of this dashboard. Every install command in the docs, the README and the messages
the code prints installs from the GitLab repository, a local wheel or the checkout
(docs/getting-started/installation.md).
"""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
REPOSITORY = "gitlab.ewi.tudelft.nl/reit/slurm-usage-history"
# The changelog records what earlier versions said; it is history, not instructions
TEXT_FILES = sorted(
    path
    for path in [*(ROOT / "docs").rglob("*.md"), ROOT / "README.md", *(ROOT / "src").rglob("*.py")]
    if path.name != "changelog.md"
)
# An install command up to its first argument that is not an option or an option's value
INSTALL = re.compile(
    r"\b(?:pip3?|uv pip|uv tool) install\s+"
    r"(?:--?[\w-]+(?:[ =](?![\'\"]?slurm)[^\s\'\"]+)?\s+)*"  # options and their values
    r"(?P<target>[^\n]*)"
)


def install_commands(path: Path) -> list[tuple[int, str]]:
    """(line, command) for every install command whose package argument is this project or its repository."""
    return [
        (number, match.group(0))
        for number, line in enumerate(path.read_text().splitlines(), start=1)
        for match in INSTALL.finditer(line)
        if re.match(r"[\'\"]?(?:slurm[-_]dashboard|git\+|https?://\S*slurm-usage-history|\S+\.whl)", match["target"])
    ]


PACKAGE = "slurm-usage-history"


def from_this_project(command: str) -> bool:
    """A wheel, the checkout, or the repository URL with the package named slurm-usage-history (if named at all)."""
    if ".whl" in command or re.search(r"-e\s+[\"']?\.", command):
        return True
    names = re.findall(r"(?:^|[\s'\"=])(slurm[-_][a-z-]+)\[", command)
    return REPOSITORY in command and all(name == PACKAGE for name in names)


@pytest.mark.parametrize("path", TEXT_FILES, ids=lambda p: str(p.relative_to(ROOT)))
def test_every_install_command_names_this_projects_source(path):
    wrong = [f"{number}: {command}" for number, command in install_commands(path) if not from_this_project(command)]

    assert wrong == []


@pytest.mark.parametrize("path", TEXT_FILES, ids=lambda p: str(p.relative_to(ROOT)))
def test_clone_and_install_urls_use_the_canonical_repository(path):
    stale = [
        f"{number}: {line.strip()}"
        for number, line in enumerate(path.read_text().splitlines(), start=1)
        if "gitlab.ewi.tudelft.nl/sdrwacker/slurm-usage-history.git" in line
    ]

    assert stale == []


@pytest.mark.parametrize("path", TEXT_FILES, ids=lambda p: str(p.relative_to(ROOT)))
def test_nothing_links_to_the_other_projects_pypi_page(path):
    assert "pypi.org/project/slurm-dashboard" not in path.read_text()
    assert "shields.io/pypi/" not in path.read_text()


@pytest.mark.parametrize(
    "command",
    [
        "pip install slurm-dashboard[web]",
        "sudo -u slurmusage pip install slurm-dashboard[web]",
        "pip install --upgrade slurm-dashboard[web]",
        "uv tool install --python 3.12 'slurm-dashboard[agent]'",
        "pip install --index-url https://test.pypi.org/simple/ slurm-dashboard[web]",
        'pip install "slurm-dashboard[all] @ git+https://gitlab.ewi.tudelft.nl/sdrwacker/slurm-usage-history.git"',
        'pip install "slurm-dashboard[all] @ git+https://gitlab.ewi.tudelft.nl/reit/slurm-usage-history.git"',
        "pip install 'git+https://gitlab.ewi.tudelft.nl/reit/slurm-usage-history.git#egg=slurm-dashboard[agent]'",
    ],
)
def test_the_gate_catches_installs_from_elsewhere(tmp_path, command):
    doc = tmp_path / "doc.md"
    doc.write_text(command + "\n")

    assert [c for _, c in install_commands(doc) if not from_this_project(c)]


def test_the_gate_ignores_prose_about_the_tools(tmp_path):
    doc = tmp_path / "doc.md"
    doc.write_text("`uv tool install` creates an environment and puts `slurm-dashboard` on your PATH\n")

    assert install_commands(doc) == []


def test_the_package_is_named_after_the_repository_and_keeps_its_commands():
    import tomllib

    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]

    assert project["name"] == PACKAGE
    assert {"slurm-dashboard", "slurm-dashboard-server", "slurm-dashboard-wait-times"} <= set(project["scripts"])
    assert all(PACKAGE + "[" in r for r in project["optional-dependencies"]["all"] if r.startswith("slurm"))


def test_the_admin_panel_shows_the_renamed_package():
    panel = (ROOT / "frontend" / "src" / "pages" / "cluster" / "setupCommand.ts").read_text()

    assert f"const AGENT_PACKAGE = '{PACKAGE}[agent]';" in panel


# A release tag, the documented placeholder for one, or a commit
PINNED = re.compile(re.escape(REPOSITORY) + r"(\.git)?(@v(\d+\.\d+\.\d+|X\.Y\.Z)|@[0-9a-f]{7,40}|/-/archive/v)")


@pytest.mark.parametrize("path", TEXT_FILES, ids=lambda p: str(p.relative_to(ROOT)))
def test_every_install_from_the_repository_names_a_release(path):
    moving = [
        f"{number}: {command}"
        for number, command in install_commands(path)
        if REPOSITORY in command and not PINNED.search(command)
    ]

    assert moving == []


def test_the_pin_check_catches_the_moving_branch():
    assert not PINNED.search(f"git+https://{REPOSITORY}.git'")
    assert not PINNED.search(f"https://{REPOSITORY}/-/archive/main/x.tar.gz")
    assert PINNED.search(f"git+https://{REPOSITORY}.git@v0.8.13'")
