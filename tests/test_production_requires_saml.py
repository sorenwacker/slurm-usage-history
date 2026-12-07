"""Production rules are the default: only ENVIRONMENT=development may run without SAML, and every example says so."""

import json
import re
from pathlib import Path

import pytest
import yaml
from backend.app import main
from backend.app.core import saml_auth
from backend.app.core.config import Settings, get_settings
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("environment", ["production", "prod", "staging", "Staging", "", "prodution", "test"])
def test_production_rules_apply_to_every_environment_but_development(environment):
    assert Settings(environment=environment).production_rules_apply()


@pytest.mark.parametrize("environment", ["development", "dev", "Development"])
def test_development_is_exempt(environment):
    assert not Settings(environment=environment).production_rules_apply()


def test_the_dashboard_refuses_to_start_without_saml_under_production_rules(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "staging")
    monkeypatch.setenv("ENABLE_SAML", "false")
    get_settings.cache_clear()

    with pytest.raises(RuntimeError, match="ENABLE_SAML"), TestClient(main.app):
        pass


def test_development_may_run_without_saml(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setenv("ENABLE_SAML", "false")
    get_settings.cache_clear()

    main.require_authentication()


def test_production_with_saml_may_start(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("ENABLE_SAML", "true")
    get_settings.cache_clear()

    main.require_authentication()


def test_staging_refuses_lax_saml_settings(tmp_path, monkeypatch):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"strict": False, "debug": False, "sp": {}, "idp": {}}))
    monkeypatch.setenv("SAML_SETTINGS_PATH", str(path))
    monkeypatch.setattr(get_settings(), "environment", "staging")

    with pytest.raises(ValueError, match="strict"):
        saml_auth.load_saml_settings()


def test_staging_refuses_saml_login_over_http():
    source = (ROOT / "backend/app/api/saml.py").read_text()
    # The HTTPS check of the ACS uses the same rule as everything else
    assert "production_rules_apply()" in source
    assert "is_production()" not in source


def test_compose_passes_the_environment_through_and_defaults_to_production_rules():
    service = yaml.safe_load((ROOT / "docker-compose.yml").read_text())["services"]["dashboard"]
    env = dict(entry.split("=", 1) for entry in service["environment"])

    assert env["ENVIRONMENT"] == "${ENVIRONMENT:-production}"
    assert env["ENABLE_SAML"] == "${ENABLE_SAML:-false}"


DOC_FILES = [*sorted((ROOT / "docs").rglob("*.md")), ROOT / "README.md", ROOT / ".env.example"]


def blocks(path):
    """Fenced code blocks of a Markdown file; an example env file counts as one block."""
    text = path.read_text()
    if path.suffix != ".md":
        return [text]
    return re.findall(r"```.*?\n(.*?)```", text, flags=re.DOTALL)


@pytest.mark.parametrize("path", DOC_FILES, ids=lambda p: str(p.relative_to(ROOT)))
def test_every_example_without_saml_sets_development(path):
    for block in blocks(path):
        if re.search(r"^\s*ENABLE_SAML=false", block, flags=re.MULTILINE):
            assert re.search(r"^\s*ENVIRONMENT=development", block, flags=re.MULTILINE), block
