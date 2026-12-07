"""Install instructions name this project's source, never the PyPI name "slurm-dashboard".

On PyPI, "slurm-dashboard" belongs to an unrelated project, so a bare `pip install slurm-dashboard` installs someone
else's code. Every install command in the docs, the README and the messages the code prints installs from the GitLab
repository, a local wheel or the checkout (docs/getting-started/installation.md).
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
INSTALL = re.compile(r"\b(?:pip3?|uv pip|uv tool) install\b[^\n]*")


def install_commands(path: Path) -> list[tuple[int, str]]:
    return [
        (number, match.group(0))
        for number, line in enumerate(path.read_text().splitlines(), start=1)
        for match in INSTALL.finditer(line)
        if re.search(r"slurm[-_]dashboard|slurm-usage-history", match.group(0))
    ]


def from_this_project(command: str) -> bool:
    return REPOSITORY in command or ".whl" in command or re.search(r"-e\s+[\"']?\.", command) is not None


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


def test_the_gate_catches_a_bare_pypi_install(tmp_path):
    doc = tmp_path / "doc.md"
    doc.write_text("pip install slurm-dashboard[web]\n")

    assert not all(from_this_project(command) for _, command in install_commands(doc))
