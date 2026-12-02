"""Declared dependency ranges must exclude versions with known exploitable advisories."""

import re
import subprocess
import tomllib
from pathlib import Path

import pytest
from packaging.requirements import Requirement
from packaging.version import Version

ROOT = Path(__file__).resolve().parent.parent

# package -> first fixed version, with the advisory it closes
FLOORS = {
    # CVE-2023-47248: deserialisation of untrusted IPC/Parquet extension types; the backend parses agent uploads
    "pyarrow": Version("14.0.1"),
}


def declared_requirements():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    yield from (("pyproject.toml", spec) for spec in project.get("dependencies", []))
    for extra, specs in project.get("optional-dependencies", {}).items():
        yield from ((f"pyproject.toml[{extra}]", spec) for spec in specs)
    tracked = subprocess.run(
        ["git", "ls-files", "*requirements*.txt"], cwd=ROOT, capture_output=True, check=True, text=True
    )
    for name in tracked.stdout.split():
        for raw in (ROOT / name).read_text().splitlines():
            spec = re.sub(r"#.*", "", raw).strip()
            if spec:
                yield name, spec


@pytest.mark.parametrize(("package", "floor"), FLOORS.items())
def test_every_declaration_excludes_vulnerable_versions(package, floor):
    too_low = []
    for source, spec in declared_requirements():
        requirement = Requirement(spec)
        if requirement.name.lower() != package:
            continue
        lower_bounds = [Version(s.version) for s in requirement.specifier if s.operator in (">=", ">", "==", "~=")]
        if not lower_bounds or max(lower_bounds) < floor:
            too_low.append(f"{source}: {spec}")

    assert too_low == []
