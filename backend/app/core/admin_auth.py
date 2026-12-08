"""Admin authentication and authorization."""

import logging
import secrets
from datetime import timedelta

import jwt
from fastapi import Cookie, Depends, HTTPException, status

from ..models.admin_models import AdminRole
from .clock import utc_now
from .config import get_settings

settings = get_settings()
logger = logging.getLogger(__name__)

# The admin token lives only in this cookie (HttpOnly, SameSite=Strict); see docs/user-guide/configuration.md
ADMIN_SESSION_COOKIE = "admin_session"
# /api covers the admin routes and the admin data reload at /api/data/reload
ADMIN_SESSION_PATH = "/api"

# Value older example files shipped; treated as unset so it can never sign a token
PLACEHOLDER_SECRET_KEY = "change-this-to-a-random-secret-key-in-production"  # noqa: S105 - the known placeholder


def resolve_signing_key(configured: str | None) -> str:
    """The configured ADMIN_SECRET_KEY, or a random per-process key when it is unset or the placeholder."""
    if configured and configured != PLACEHOLDER_SECRET_KEY:
        return configured
    logger.warning("ADMIN_SECRET_KEY is not set; using a random key, so admin sessions end when the server restarts")
    return secrets.token_urlsafe(48)


# JWT Configuration
SECRET_KEY = resolve_signing_key(settings.admin_secret_key)
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 8  # as long as the SAML session (docs/user-guide/configuration.md, Sessions)


def create_access_token(data: dict, expires_delta: timedelta | None = None) -> str:
    """Create JWT access token."""
    to_encode = data.copy()
    expire = utc_now() + (expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES))

    # jti: the session ID a logout records as ended
    to_encode.update({"exp": expire, "jti": secrets.token_urlsafe(16)})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def verify_token(admin_session: str | None = Cookie(default=None)) -> str:
    """Verify the admin_session cookie's token and return its subject, if the subject is still on an admin list.

    An Authorization header is not read: the token exists only in the HttpOnly cookie.
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
    )
    if not admin_session:
        raise credentials_exception

    try:
        token = admin_session
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        from .saml_auth import session_ended

        username = payload.get("sub")
        if not isinstance(username, str) or session_ended(payload) or admin_role(username) is None:
            raise credentials_exception
        return username
    except jwt.PyJWTError as e:
        raise credentials_exception from e


# Token subject issued only in development with SAML off, where every page is public anyway
DEVELOPMENT_ADMIN = "development"


def development_without_saml() -> bool:
    """Whether the dashboard runs in development with SAML off, the only setting that opens the admin panel freely."""
    from .saml_auth import is_saml_enabled

    return not get_settings().production_rules_apply() and not is_saml_enabled()


def admin_role(subject: str) -> AdminRole | None:
    """The role of a token subject now: an email has its listed role; the development subject only in development."""
    if subject == DEVELOPMENT_ADMIN:
        return AdminRole.SUPERADMIN if development_without_saml() else None
    return get_settings().get_email_role(subject)


def generate_api_key() -> str:
    """Generate a secure random API key."""
    return secrets.token_urlsafe(32)


async def get_current_superadmin(subject: str = Depends(verify_token)) -> str:
    """The token subject, if it holds the superadmin role now; every admin panel route depends on this.

    Raises:
        HTTPException: 403 for a subject whose role is admin
    """
    if admin_role(subject) is not AdminRole.SUPERADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="The admin panel requires the superadmin role"
        )
    return subject
