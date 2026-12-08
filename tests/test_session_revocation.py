"""Sessions last 8 hours and end everywhere on logout (docs/user-guide/configuration.md, Sessions)."""

from datetime import timedelta

import jwt
import pytest
from backend.app.api import saml as saml_api
from backend.app.core import admin_auth, saml_auth
from backend.app.core.clock import utc_now
from backend.app.core.config import get_settings
from backend.app.db.clusters import get_cluster_db
from backend.app.main import app
from fastapi.testclient import TestClient

SECRET = "test-session-secret-of-at-least-32-bytes"
MAIL = "boss@example.org"


class FakeAuth:
    def logout(self, return_to=None):  # noqa: ARG002 - the signature of OneLogin_Saml2_Auth.logout
        return "https://idp.example.org/logout"


@pytest.fixture
def signed_in(monkeypatch):
    monkeypatch.setenv("ENABLE_SAML", "true")
    monkeypatch.setenv("SECRET_KEY", SECRET)
    monkeypatch.setattr(get_settings(), "superadmin_emails", MAIL)
    monkeypatch.setattr(saml_api, "init_saml_auth", lambda _request: FakeAuth())
    return {
        "session_token": saml_auth.create_session_token({"username": "boss", "attributes": {"mail": [MAIL]}}),
        "admin_session": admin_auth.create_access_token({"sub": MAIL}),
    }


def client(cookies):
    return TestClient(app, base_url="https://testserver", cookies=cookies)


def test_logout_ends_both_cookies_everywhere(signed_in):
    # A second browser, or a stolen copy, holding the same cookies
    copy = client(dict(signed_in))
    assert copy.get("/saml/me").status_code == 200
    assert copy.get("/api/admin/session").status_code == 200

    client(dict(signed_in)).get("/saml/logout", follow_redirects=False)

    assert copy.get("/saml/me").status_code == 401
    assert copy.get("/api/admin/session").status_code == 401


def test_a_session_cookie_without_a_session_id_is_refused(signed_in):
    expires = utc_now() + timedelta(hours=1)
    old = jwt.encode({"username": "boss", "attributes": {"mail": [MAIL]}, "exp": expires}, SECRET, algorithm="HS256")

    assert client({"session_token": old}).get("/saml/me").status_code == 401


def test_an_admin_cookie_without_a_session_id_is_refused(signed_in):
    old = jwt.encode({"sub": MAIL, "exp": utc_now() + timedelta(hours=1)}, admin_auth.SECRET_KEY, algorithm="HS256")

    assert client({"admin_session": old}).get("/api/admin/session").status_code == 401


def test_sessions_last_eight_hours(signed_in, monkeypatch):
    session = jwt.decode(signed_in["session_token"], SECRET, algorithms=["HS256"])
    admin = jwt.decode(signed_in["admin_session"], admin_auth.SECRET_KEY, algorithms=["HS256"])
    now = utc_now().timestamp()

    assert session["exp"] - now == pytest.approx(8 * 3600, abs=60)
    assert admin["exp"] - now == pytest.approx(8 * 3600, abs=60)
    assert saml_auth.SESSION_HOURS == 8
    assert admin_auth.ACCESS_TOKEN_EXPIRE_MINUTES == 8 * 60


def test_ended_sessions_are_pruned_once_they_would_have_expired():
    db = get_cluster_db()
    db.end_session("expired", utc_now() - timedelta(minutes=1))
    db.end_session("current", utc_now() + timedelta(hours=1))

    assert db.session_ended("current")
    assert not db.session_ended("expired")
    assert "expired" not in db._read_db().get("ended_sessions", {})
