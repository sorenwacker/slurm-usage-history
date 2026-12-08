"""SAML authentication module for SSO."""

import json
import os
import re
import secrets
from collections.abc import Callable
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import Cookie, HTTPException, Request, status
from onelogin.saml2.auth import OneLogin_Saml2_Auth

from .clock import utc_now
from .config import get_settings
from .errors import server_error

settings = get_settings()


def load_saml_settings() -> dict:
    """Load SAML settings from configuration file.

    Returns:
        Dictionary containing SAML settings

    Raises:
        FileNotFoundError: If settings file doesn't exist
        JSONDecodeError: If settings file is invalid
        ValueError: If production runs with settings that skip response validation
    """
    saml_settings_path = os.getenv("SAML_SETTINGS_PATH", "saml/settings.json")

    if not os.path.exists(saml_settings_path):
        msg = f"SAML settings file not found: {saml_settings_path}"
        raise FileNotFoundError(msg)

    with open(saml_settings_path) as f:
        saml_settings = json.load(f)

    if get_settings().production_rules_apply():
        check_production_saml_settings(saml_settings)

    # Load certificates from files
    cert_path = Path(saml_settings_path).parent / "certs"
    sp_cert_file = cert_path / "sp.crt"
    sp_key_file = cert_path / "sp.key"

    if sp_cert_file.exists():
        with open(sp_cert_file) as f:
            saml_settings["sp"]["x509cert"] = f.read()

    if sp_key_file.exists():
        with open(sp_key_file) as f:
            saml_settings["sp"]["privateKey"] = f.read()

    return saml_settings


def check_production_saml_settings(saml_settings: dict) -> None:
    """Raise unless the settings make python3-saml validate audience, destination, issuer and time.

    With ``strict`` false the library skips audience, destination, issuer and
    timestamp checks, so an assertion issued to another service provider, or an
    expired one, would be accepted. Signatures need no setting: the library
    rejects a response in which neither the Response nor the Assertion is signed.

    Raises:
        ValueError: Naming every setting that is not production-safe
    """
    problems = []
    if saml_settings.get("strict") is not True:
        problems.append("strict must be true")
    if saml_settings.get("debug"):
        problems.append("debug must be false")
    if problems:
        msg = "SAML settings are not safe for production: " + "; ".join(problems)
        raise ValueError(msg)


# Cookie that binds a SAML response to the login this browser started
LOGIN_STATE_COOKIE = "saml_request"
LOGIN_STATE_MINUTES = 10


def create_login_state(request_id: str) -> str:
    """Signed, short-lived token carrying the AuthnRequest ID of a login in progress."""
    from datetime import timedelta

    import jwt

    expires = utc_now() + timedelta(minutes=LOGIN_STATE_MINUTES)
    return jwt.encode({"rid": request_id, "exp": expires}, _session_secret(), algorithm="HS256")


def read_login_state(token: str | None) -> str | None:
    """The AuthnRequest ID from a login-state token, or None if absent, expired or not signed by this server."""
    import jwt

    if not token:
        return None
    try:
        request_id = jwt.decode(token, _session_secret(), algorithms=["HS256"]).get("rid")
    except jwt.InvalidTokenError:
        return None
    return request_id if isinstance(request_id, str) else None


def _session_secret() -> str:
    secret_key = os.getenv("SECRET_KEY")
    if not secret_key:
        msg = "Secret key not configured"
        raise ValueError(msg)
    return secret_key


def init_saml_auth(request: Request) -> OneLogin_Saml2_Auth:
    """Initialize SAML auth object from request.

    Args:
        request: FastAPI request object

    Returns:
        Configured SAML auth object
    """
    # Prepare request data in format expected by python3-saml
    request_data = {
        "https": "on" if request.url.scheme == "https" else "off",
        "http_host": request.url.hostname,
        "server_port": request.url.port or (443 if request.url.scheme == "https" else 80),
        "script_name": request.url.path,
        "get_data": dict(request.query_params),
        "post_data": {},
    }

    saml_settings = load_saml_settings()
    return OneLogin_Saml2_Auth(request_data, saml_settings)


# Mail attributes, in the order they are tried
MAIL_ATTRIBUTES = ("email", "mail", "emailAddress", "urn:oid:0.9.2342.19200300.100.1.3")
# eduPersonPrincipalName: user@scope, where a federation checks the scope against the asserting institution
PRINCIPAL_NAME_ATTRIBUTES = ("eduPersonPrincipalName", "urn:oid:1.3.6.1.4.1.5923.1.1.1.6")
# The netid attribute; the session username falls back to the NameID when none of these or the free-form names exist
UID_ATTRIBUTES = ("uid", "urn:oid:0.9.2342.19200300.100.1.1")
FREE_FORM_NAME_ATTRIBUTES = ("username", "http://schemas.xmlsoap.org/ws/2005/05/identity/claims/name")
NETID_PATTERN = re.compile(r"[A-Za-z0-9._-]+")


def _first_values(attributes: dict, names: tuple[str, ...]) -> list[str]:
    values = []
    for name in names:
        found = attributes.get(name)
        if isinstance(found, list) and found and isinstance(found[0], str):
            values.append(found[0])
    return values


def saml_netid_address(user: dict, uid_domain: str) -> str | None:
    """``<netid>@<uid_domain>`` for a SAML user, or None.

    The netid is the ``uid`` attribute, or the NameID (the session username) when the IdP
    released no ``uid``, ``username`` or name claim; free-form name attributes are never used.
    Only meaningful when the one trusted IdP is a single institution's own login service.
    """
    if not uid_domain:
        return None
    attributes = user.get("attributes") or {}
    uids = _first_values(attributes, UID_ATTRIBUTES)
    if uids:
        netid = uids[0]
    elif any(name in attributes for name in FREE_FORM_NAME_ATTRIBUTES):
        return None
    else:
        netid = user.get("username") or ""
    if not NETID_PATTERN.fullmatch(netid):
        return None
    return f"{netid.lower()}@{uid_domain.lower()}"


def saml_admin_candidates(user: dict, uid_domain: str) -> list[str]:
    """The identifiers compared with the admin lists: mail, scoped principal name, then the netid address."""
    attributes = user.get("attributes") or {}
    candidates = _first_values(attributes, MAIL_ATTRIBUTES) + _first_values(attributes, PRINCIPAL_NAME_ATTRIBUTES)
    netid_address = saml_netid_address(user, uid_domain)
    return candidates + ([netid_address] if netid_address else [])


def saml_admin_identity(user: dict, is_admin_email: Callable[[str], bool], uid_domain: str) -> str | None:
    """The identifier under which a SAML user is on the admin lists, or None.

    The released mail address and the scoped eduPersonPrincipalName are compared; the
    netid only when ``uid_domain`` is set (``SAML_UID_DOMAIN``), because the same uid
    exists at other institutions of a federation.
    """
    return next((candidate for candidate in saml_admin_candidates(user, uid_domain) if is_admin_email(candidate)), None)


def _origin(url: str) -> str | None:
    """scheme://host[:port] of an absolute http(s) URL without user info, else None."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname or "@" in parts.netloc:
        return None
    return f"{parts.scheme}://{parts.netloc.lower()}"


def safe_redirect_target(target: str | None, own_origin: str, allowed_origins: list[str]) -> str:
    """The target if it stays on the dashboard, else "/"; see docs/deployment/saml-setup.md.

    Args:
        target: The requested redirect, from ``redirect_to`` or the IdP's ``RelayState``
        own_origin: The dashboard's origin as the request reached it, e.g. ``https://dashboard.example.org``
        allowed_origins: Further origins the frontend may run on (``CORS_ORIGINS``)

    Returns:
        A path starting with a single "/", an absolute URL on an allowed origin, or "/"
    """
    # Browsers drop tabs and newlines and read backslashes as slashes, so "/\t/x" or "/\\x" would leave the site
    if not target or any(c.isspace() or ord(c) < 32 or c == "\\" for c in target):
        return "/"
    if target.startswith("/"):
        return target if not target.startswith("//") else "/"
    origin = _origin(target)
    allowed = {o.rstrip("/").lower() for o in [own_origin, *allowed_origins]}
    return target if origin is not None and origin in allowed else "/"


def may_see_user_data(user: dict) -> bool:
    """Whether a session may see per-user data: admins and superadmins, or anyone when SAML is disabled."""
    if not is_saml_enabled():
        return True
    current = get_settings()
    return saml_admin_identity(user, current.is_admin_email, current.saml_uid_domain) is not None


def refuse_per_user_request(user: dict, users: list[str] | None, color_by: str | None) -> None:
    """Refuse a request that filters by user or colours by User from a session without per-user access.

    Raises:
        HTTPException: 403 when the request needs per-user data the session may not see
    """
    if (users or color_by == "User") and not may_see_user_data(user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Per-user data is available to admins only")


def is_saml_enabled() -> bool:
    """Check if SAML authentication is enabled.

    Returns:
        True if SAML is enabled, False otherwise
    """
    return os.getenv("ENABLE_SAML", "false").lower() == "true"


async def get_current_user_saml(session_token: str | None = Cookie(None, alias="session_token")) -> dict:
    """Get current user from SAML session token.

    Args:
        session_token: JWT session token from cookie

    Returns:
        User information dictionary

    Raises:
        HTTPException: If user is not authenticated
    """
    if not is_saml_enabled():
        # SAML is disabled, allow access
        return {"username": "anonymous", "attributes": {}}

    if not session_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Verify JWT token
    import jwt

    secret_key = os.getenv("SECRET_KEY")
    if not secret_key:
        raise server_error(operation="Secret key not configured")

    try:
        payload = jwt.decode(session_token, secret_key, algorithms=["HS256"])
    except jwt.ExpiredSignatureError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired",
            headers={"WWW-Authenticate": "Bearer"},
        ) from e
    except jwt.InvalidTokenError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid session token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from e
    if session_ended(payload):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session ended",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return payload


# Lifetime of the session and admin cookies (docs/user-guide/configuration.md, Sessions)
SESSION_HOURS = 8


def session_ended(payload: dict) -> bool:
    """Whether a decoded session or admin token was ended by a logout, or carries no session ID to check."""
    from ..db.clusters import get_cluster_db

    session_id = payload.get("jti")
    return not isinstance(session_id, str) or get_cluster_db().session_ended(session_id)


def end_session(token: str | None, secret_key: str) -> None:
    """Record the session of a signed token as ended everywhere; an unreadable or expired token needs nothing."""
    from datetime import UTC, datetime

    import jwt

    from ..db.clusters import get_cluster_db

    if not token:
        return
    try:
        payload = jwt.decode(token, secret_key, algorithms=["HS256"])
    except jwt.InvalidTokenError:
        return
    if isinstance(payload.get("jti"), str) and "exp" in payload:
        get_cluster_db().end_session(payload["jti"], datetime.fromtimestamp(payload["exp"], tz=UTC))


def create_session_token(user_data: dict, expiry_hours: int = SESSION_HOURS) -> str:
    """Create JWT session token for user.

    Args:
        user_data: User information to encode
        expiry_hours: Token expiry time in hours

    Returns:
        JWT token string
    """
    from datetime import timedelta

    import jwt

    secret_key = os.getenv("SECRET_KEY")
    if not secret_key:
        msg = "Secret key not configured"
        raise ValueError(msg)

    payload = {
        **user_data,
        "exp": utc_now() + timedelta(hours=expiry_hours),
        "iat": utc_now(),
        # The session ID a logout records as ended
        "jti": secrets.token_urlsafe(16),
    }

    return jwt.encode(payload, secret_key, algorithm="HS256")
