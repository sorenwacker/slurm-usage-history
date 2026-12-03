"""A release is blocked by any known advisory in the locked dependencies unless it is accepted with a reason."""

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
spec = importlib.util.spec_from_file_location("audit_dependencies", ROOT / "scripts" / "audit_dependencies.py")
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)

PIP_REPORT = {
    "dependencies": [
        {"name": "pyarrow", "version": "14.0.2", "vulns": [{"id": "PYSEC-2024-161", "fix_versions": ["17.0.0"]}]},
        {"name": "requests", "version": "2.32.5", "vulns": []},
    ]
}
NPM_REPORT = {
    "vulnerabilities": {
        "lodash": {
            "name": "lodash",
            "severity": "high",
            "via": [
                {"source": 1, "url": "https://github.com/advisories/GHSA-aaaa-bbbb-cccc", "title": "x"},
                "other-pkg",
            ],
        }
    }
}


def write(tmp_path, name, content):
    path = tmp_path / name
    path.write_text(content if isinstance(content, str) else json.dumps(content))
    return path


def run(tmp_path, pip=PIP_REPORT, npm=NPM_REPORT, ignores=""):
    return audit.main(
        [
            str(write(tmp_path, "pip.json", pip)),
            str(write(tmp_path, "npm.json", npm)),
            str(write(tmp_path, "i.toml", ignores)),
        ]
    )


def accept(advisory, reason="does not apply because ..."):
    return f'[[ignore]]\nid = "{advisory}"\nreason = "{reason}"\n'


def test_unaccepted_advisories_fail_the_release(tmp_path, capsys):
    assert run(tmp_path) == 1
    out = capsys.readouterr().out
    assert "PYSEC-2024-161" in out
    assert "GHSA-aaaa-bbbb-cccc" in out


def test_advisories_accepted_with_a_reason_pass(tmp_path):
    assert run(tmp_path, ignores=accept("PYSEC-2024-161") + accept("GHSA-aaaa-bbbb-cccc")) == 0


def test_an_accepted_advisory_without_a_reason_fails(tmp_path, capsys):
    assert run(tmp_path, ignores=accept("PYSEC-2024-161", reason=" ") + accept("GHSA-aaaa-bbbb-cccc")) == 1
    assert "reason" in capsys.readouterr().out


def test_an_entry_that_no_longer_matches_fails(tmp_path, capsys):
    ignores = accept("PYSEC-2024-161") + accept("GHSA-aaaa-bbbb-cccc") + accept("GHSA-gone-gone-gone")
    assert run(tmp_path, ignores=ignores) == 1
    assert "GHSA-gone-gone-gone" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("pip", "npm"),
    [("not json", NPM_REPORT), (PIP_REPORT, {"error": {"code": "ENOTFOUND"}}), ({}, NPM_REPORT)],
    ids=["unreadable pip report", "npm audit error", "pip report without dependencies"],
)
def test_a_report_that_did_not_run_fails(tmp_path, pip, npm):
    # The audit could not check anything; a release gate must not read that as clean
    assert run(tmp_path, pip=pip, npm=npm, ignores=accept("PYSEC-2024-161") + accept("GHSA-aaaa-bbbb-cccc")) == 1


def test_the_repository_ignore_file_is_valid():
    for entry in audit.load_ignores(ROOT / "audit-ignore.toml"):
        assert entry["reason"].strip()
