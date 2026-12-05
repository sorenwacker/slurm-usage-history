"""The admin login page offers SAML sign-in and says why a signed-in user is refused."""

from pathlib import Path

PAGE = Path(__file__).resolve().parents[1] / "frontend" / "src" / "pages" / "AdminLogin.tsx"


def test_the_admin_login_page_decides_with_the_tested_login_state():
    source = PAGE.read_text()

    assert "adminLoginState(" in source
    assert "adminSamlLoginUrl(" in source


def test_the_admin_login_page_does_not_redirect_visitors_to_saml_on_load():
    # getCurrentUser goes through the global axios 401 handler, which sends the page to the IdP;
    # the password form was unreachable without a SAML session
    source = PAGE.read_text()

    assert "getCurrentUser" not in source
    assert "getSignedInUser" in source
