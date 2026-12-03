"""Ignore rules keep secrets out of git and images without hiding configuration that should be shared."""

import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]


def ignored(path):
    return subprocess.run(["git", "check-ignore", "-q", "--no-index", path], cwd=ROOT, check=False).returncode == 0


def tracked(path):
    return (
        subprocess.run(
            ["git", "ls-files", "--error-unmatch", path], cwd=ROOT, capture_output=True, check=False
        ).returncode
        == 0
    )


@pytest.mark.parametrize("path", [".dockerignore", ".gitleaks.toml", ".github/dependabot.yml", "frontend/.gitignore"])
def test_shared_configuration_is_not_ignored(path):
    # A blanket ".*" rule silently kept new dotfile configuration local to whoever created it
    assert not ignored(path)


@pytest.mark.parametrize("path", [".env", "backend/.env", "frontend/.env.production", ".venv/x", ".claude/x"])
def test_secrets_and_local_state_stay_ignored(path):
    assert ignored(path)


def test_dockerignore_is_tracked():
    assert tracked(".dockerignore")


@pytest.mark.parametrize("pattern", ["**/.env", "**/.env.*", "**/data/", "**/certs/", "**/*.key", "**/*.pem"])
def test_dockerignore_keeps_secrets_and_runtime_data_out_of_images(pattern):
    # COPY backend ./backend would otherwise put backend/.env or backend/data/clusters.json into an image layer
    assert pattern in (ROOT / ".dockerignore").read_text().splitlines()
