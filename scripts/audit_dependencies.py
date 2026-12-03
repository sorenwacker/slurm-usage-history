"""Release gate: fail on known advisories in the locked Python and npm dependencies.

Usage: audit_dependencies.py PIP_AUDIT_JSON NPM_AUDIT_JSON IGNORE_TOML

The reports come from ``pip-audit --format json`` and ``npm audit --json``. An advisory
is accepted only by an entry in the ignore file that gives a reason. Entries that no
longer match an advisory fail too, so the list does not outlive its reasons. A report
that is missing, unreadable or holds an error fails: an audit that did not run must not
pass as clean.
"""

import json
import re
import sys
import tomllib
from pathlib import Path

GHSA = re.compile(r"GHSA-[a-z0-9]{4}-[a-z0-9]{4}-[a-z0-9]{4}")


class ReportError(Exception):
    """A report shows that its audit did not run."""


def load_ignores(path: Path) -> list[dict]:
    """The accepted advisories, each a dict with ``id`` and ``reason``."""
    return tomllib.loads(path.read_text()).get("ignore", [])


def _read_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text())
    except (OSError, json.JSONDecodeError) as e:
        msg = f"{path}: {e}"
        raise ReportError(msg) from e


def python_advisories(path: Path) -> dict[str, str]:
    """Advisory id -> 'package version' from a pip-audit JSON report."""
    report = _read_json(path)
    if not report.get("dependencies"):
        msg = f"{path}: no dependencies were audited"
        raise ReportError(msg)
    return {
        vuln["id"]: f"{dep['name']} {dep['version']}" for dep in report["dependencies"] for vuln in dep.get("vulns", [])
    }


def npm_advisories(path: Path) -> dict[str, str]:
    """GHSA id -> package from an npm audit JSON report."""
    report = _read_json(path)
    if "error" in report or "vulnerabilities" not in report:
        msg = f"{path}: npm audit did not complete: {report.get('error')}"
        raise ReportError(msg)
    found = {}
    for package in report["vulnerabilities"].values():
        for via in package.get("via", []):
            if isinstance(via, dict):
                match = GHSA.search(via.get("url", ""))
                if match:
                    found[match.group()] = package["name"]
    return found


def _valid(entry: dict) -> bool:
    return isinstance(entry.get("id"), str) and bool(str(entry.get("reason", "")).strip())


def main(argv: list[str]) -> int:
    """Print every unaccepted advisory and every invalid or stale ignore entry; 1 if there is any."""
    pip_report, npm_report, ignore_file = (Path(a) for a in argv)
    try:
        advisories = python_advisories(pip_report) | npm_advisories(npm_report)
    except ReportError as e:
        print(f"Audit did not run: {e}")
        return 1
    ignores = load_ignores(ignore_file)
    problems = [f"{entry}: needs an id and a reason" for entry in ignores if not _valid(entry)]
    accepted = {entry["id"] for entry in ignores if _valid(entry)}
    problems += [f"{advisory}: {where}" for advisory, where in sorted(advisories.items()) if advisory not in accepted]
    stale = sorted(accepted - set(advisories))
    problems += [f"{advisory}: accepted in {ignore_file} but no longer reported" for advisory in stale]
    for line in problems:
        print(line)
    print(f"{len(advisories)} advisories, {len(accepted)} accepted, {len(problems)} problems")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
