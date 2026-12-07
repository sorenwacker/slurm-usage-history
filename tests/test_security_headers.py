"""Every response carries the documented CSP, and the API docs are off under production rules."""

import pytest
from backend.app import main
from backend.app.core.config import get_settings
from backend.app.core.security_headers import CONTENT_SECURITY_POLICY, api_docs_urls
from fastapi.testclient import TestClient


def directives(policy: str) -> dict[str, list[str]]:
    parsed = {}
    for part in policy.split(";"):
        name, *values = part.split()
        parsed[name] = values
    return parsed


def test_the_policy_allows_only_the_dashboards_own_origin():
    policy = directives(CONTENT_SECURITY_POLICY)

    assert policy["default-src"] == ["'self'"]
    assert policy["script-src"] == ["'self'"]
    assert policy["connect-src"] == ["'self'"]
    assert policy["style-src"] == ["'self'", "'unsafe-inline'"]
    assert policy["img-src"] == ["'self'", "data:", "blob:"]
    assert policy["object-src"] == ["'none'"]
    assert policy["base-uri"] == ["'self'"]
    assert policy["form-action"] == ["'self'"]
    assert policy["frame-ancestors"] == ["'none'"]


@pytest.mark.parametrize("path", ["/api", "/api/dashboard/version", "/no-such-page", "/saml/status"])
def test_every_response_carries_the_policy(path):
    response = TestClient(main.app).get(path)

    assert response.headers["content-security-policy"] == CONTENT_SECURITY_POLICY


def test_api_docs_are_off_under_production_rules(monkeypatch):
    monkeypatch.setattr(get_settings(), "environment", "production")

    assert api_docs_urls(get_settings()) == {"docs_url": None, "redoc_url": None, "openapi_url": None}


def test_api_docs_are_on_in_development(monkeypatch):
    monkeypatch.setattr(get_settings(), "environment", "development")

    assert api_docs_urls(get_settings()) == {"docs_url": "/docs", "redoc_url": "/redoc", "openapi_url": "/openapi.json"}


def test_the_application_takes_its_docs_urls_from_the_production_rules():
    expected = api_docs_urls(get_settings())

    assert (main.app.docs_url, main.app.redoc_url, main.app.openapi_url) == (
        expected["docs_url"],
        expected["redoc_url"],
        expected["openapi_url"],
    )
