"""No tracked file may carry a usable password hash or a literal deployment credential."""

import re
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent

# A complete bcrypt hash: prefix, cost, then 53 characters of salt and digest.
# docker-compose escapes "$" as "$$", so both spellings are matched.
BCRYPT_HASH = re.compile(r"\$\$?2[aby]\$\$?\d\d\$\$?[./A-Za-z0-9]{53}")

CREDENTIAL_VARIABLES = ("ADMIN_USERS", "ADMIN_SECRET_KEY", "SECRET_KEY", "API_KEYS")


def tracked_text_files():
    names = subprocess.run(
        ["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True, text=True
    ).stdout.split("\0")
    for name in filter(None, names):
        path = ROOT / name
        if path.is_file() and not path.is_symlink():
            try:
                yield name, path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue


def test_no_tracked_file_contains_a_bcrypt_hash():
    offenders = [name for name, text in tracked_text_files() if BCRYPT_HASH.search(text)]

    assert offenders == []


@pytest.mark.parametrize("compose_file", ["docker-compose.yml"])
def test_deployment_compose_takes_credentials_from_the_environment(compose_file):
    services = yaml.safe_load((ROOT / compose_file).read_text())["services"]
    literals = []
    for service, spec in services.items():
        for entry in spec.get("environment") or []:
            key, _, value = entry.partition("=")
            if key in CREDENTIAL_VARIABLES and value and not value.startswith("${"):
                literals.append(f"{service}:{key}")

    assert literals == []
