"""Build output and reviews stay out of the repository, and the docs site loads nothing from third parties."""

import re
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).parents[1]
BUILD_OUTPUT = ("frontend/dist/", "backend/app/static/", "site/", "public/")


def tracked_files() -> list[str]:
    return subprocess.run(
        ["git", "ls-files"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()


class _IgnoreTags(yaml.SafeLoader):
    """mkdocs.yml uses !!python/name tags for Markdown extensions; their values do not matter here."""


_IgnoreTags.add_multi_constructor("", lambda _loader, _suffix, _node: None)


def mkdocs_config() -> dict:
    return yaml.load((ROOT / "mkdocs.yml").read_text(), Loader=_IgnoreTags)  # noqa: S506 - SafeLoader subclass


@pytest.mark.parametrize("prefix", BUILD_OUTPUT)
def test_build_output_is_not_tracked(prefix):
    assert [path for path in tracked_files() if path.startswith(prefix)] == []


@pytest.mark.parametrize("prefix", BUILD_OUTPUT)
def test_build_output_is_ignored(prefix):
    ignored = subprocess.run(
        ["git", "check-ignore", "-q", "--no-index", f"{prefix}probe"],
        cwd=ROOT,
        check=False,
    )
    assert ignored.returncode == 0, f"{prefix} is not in .gitignore"


def test_no_review_or_audit_is_in_the_docs():
    pattern = re.compile(r"review|audit", re.IGNORECASE)
    assert [path for path in tracked_files() if path.startswith("docs/") and pattern.search(Path(path).name)] == []


def test_the_docs_theme_loads_no_google_fonts():
    assert mkdocs_config()["theme"].get("font") is False


def test_pages_publishes_the_current_build_at_the_root():
    script = yaml.safe_load((ROOT / ".gitlab-ci.yml").read_text())["pages"]["script"]

    assert any("mkdocs build" in line and "--site-dir public" in line for line in script)
    assert not any(line.startswith("mv ") for line in script)
