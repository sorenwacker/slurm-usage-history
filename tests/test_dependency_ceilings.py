"""Every requirement has an upper bound below its next major version (docs/development/local-development.md).

uv.lock fixes what CI tests, but `uv tool install` and `pip install` resolve the declared ranges afresh, so an
open range would let a fresh agent install pick up a major release no test has run.
"""

import tomllib
from pathlib import Path

from packaging.requirements import Requirement

ROOT = Path(__file__).resolve().parent.parent
PROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text())
SELF = PROJECT["project"]["name"]


def requirements() -> list[tuple[str, Requirement]]:
    project = PROJECT["project"]
    declared = [("dependencies", r) for r in project["dependencies"]]
    declared += [(extra, r) for extra, rs in project.get("optional-dependencies", {}).items() for r in rs]
    declared += [
        (group, r) for group, rs in PROJECT.get("dependency-groups", {}).items() for r in rs if isinstance(r, str)
    ]
    return [(where, Requirement(r)) for where, r in declared]


def test_every_requirement_has_an_upper_bound():
    open_ended = [
        f"{where}: {req}"
        for where, req in requirements()
        if req.name != SELF and not any(spec.operator in ("<", "<=", "==", "~=") for spec in req.specifier)
    ]

    assert open_ended == []


def test_the_check_sees_the_requirements():
    assert len(requirements()) > 20
