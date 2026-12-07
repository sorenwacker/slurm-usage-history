"""The shipped container files follow docs/getting-started/installation.md (Container image) and the dev guide."""

import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).parents[1]
DOCKERFILES = sorted((ROOT / "docker").glob("Dockerfile*"))
COMPOSE_FILES = [ROOT / "docker-compose.yml", ROOT / "docker-compose.dev.yml"]


def instructions(path: Path) -> list[tuple[str, str]]:
    """(INSTRUCTION, arguments) per line, with continuation lines joined."""
    text = re.sub(r"\\\n", " ", path.read_text())
    return [
        (line.split(None, 1)[0].upper(), line.split(None, 1)[1] if " " in line.strip() else "")
        for line in text.splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]


@pytest.mark.parametrize("path", DOCKERFILES, ids=lambda p: p.name)
def test_every_image_is_pinned_by_digest(path):
    stages = set()
    unpinned = []
    for instruction, args in instructions(path):
        if instruction == "FROM":
            words = args.split()
            image = words[0]
            if image not in stages and "@sha256:" not in image:
                unpinned.append(image)
            if len(words) == 3 and words[1].upper() == "AS":
                stages.add(words[2])
        if instruction == "COPY":
            source = next((w.split("=", 1)[1] for w in args.split() if w.startswith("--from=")), None)
            if source and source not in stages and "@sha256:" not in source:
                unpinned.append(source)
    assert unpinned == []


def test_the_image_runs_as_an_unprivileged_user_without_reload():
    steps = instructions(ROOT / "docker" / "Dockerfile.backend")
    users = [args for instruction, args in steps if instruction == "USER"]
    command = next(args for instruction, args in reversed(steps) if instruction == "CMD")

    assert users
    assert users[-1].split(":")[0] not in ("root", "0")
    assert "--reload" not in command
    assert "run.py" not in command
    assert "--proxy-headers" in command
    assert "backend.app.main:app" in command


def test_the_image_builds_and_serves_the_frontend():
    steps = instructions(ROOT / "docker" / "Dockerfile.backend")

    assert any(instruction == "RUN" and "npm run build" in args for instruction, args in steps)
    assert any(instruction == "COPY" and "frontend/dist" in args for instruction, args in steps)


def test_compose_runs_one_dashboard_container():
    services = yaml.safe_load((ROOT / "docker-compose.yml").read_text())["services"]

    assert [s["build"]["dockerfile"] for s in services.values()] == ["docker/Dockerfile.backend"]


@pytest.mark.parametrize("path", COMPOSE_FILES, ids=lambda p: p.name)
def test_compose_ports_listen_on_localhost_only(path):
    services = yaml.safe_load(path.read_text())["services"]
    ports = [str(port) for service in services.values() for port in service.get("ports", [])]

    assert ports
    assert [port for port in ports if not port.startswith("127.0.0.1:")] == []


def test_the_identity_provider_download_is_verified():
    runs = " ".join(
        args for instruction, args in instructions(ROOT / "docker" / "Dockerfile.saml-idp") if instruction == "RUN"
    )

    assert re.search(r"sha256sum -c", runs)
    assert "| tar" not in runs


def test_the_install_guide_creates_env_private_before_writing_it():
    guide = (ROOT / "docs" / "getting-started" / "installation.md").read_text()
    creates = [m.start() for m in re.finditer(r"install -m 600 [^\n]*\.env", guide)]
    writes = [m.start() for m in re.finditer(r"tee [^\n]*\.env", guide)]

    assert writes
    assert all(any(c < w for c in creates) for w in writes)


def test_no_separate_frontend_image_remains():
    assert not (ROOT / "docker" / "Dockerfile.frontend").exists()
    assert not (ROOT / "frontend" / "nginx.conf").exists()
