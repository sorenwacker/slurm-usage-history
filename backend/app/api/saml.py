"""SAML SSO endpoints."""

import logging

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import RedirectResponse

from ..core.admin_auth import ADMIN_SESSION_COOKIE, ADMIN_SESSION_PATH
from ..core.config import get_settings
from ..core.errors import server_error
from ..core.saml_auth import (
    LOGIN_STATE_COOKIE,
    LOGIN_STATE_MINUTES,
    SESSION_HOURS,
    create_login_state,
    create_session_token,
    end_session,
    get_current_user_saml,
    init_saml_auth,
    is_saml_enabled,
    read_login_state,
    safe_redirect_target,
    saml_admin_candidates,
    saml_admin_identity,
)
from ..models.admin_models import AdminRole

router = APIRouter()


def _dashboard_target(request: Request, target: str | None) -> str:
    """The redirect target if it stays on the dashboard or an origin in CORS_ORIGINS, else "/"."""
    own_origin = f"{request.url.scheme}://{request.url.netloc}"
    return safe_redirect_target(target, own_origin, get_settings().get_cors_origins())


def _end_sessions(request: Request) -> None:
    """End the browser's session and admin cookies everywhere, not only in this browser."""
    import os

    from ..core.admin_auth import SECRET_KEY as ADMIN_SECRET_KEY

    end_session(request.cookies.get("session_token"), os.getenv("SECRET_KEY", ""))
    end_session(request.cookies.get(ADMIN_SESSION_COOKIE), ADMIN_SECRET_KEY)


@router.get("/login")
async def saml_login(request: Request, redirect_to: str | None = None):
    """Initiate SAML login.

    Args:
        request: FastAPI request object
        redirect_to: Optional URL to redirect to after login

    Returns:
        Redirect to IdP login page
    """
    if not is_saml_enabled():
        raise HTTPException(
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            detail="SAML authentication is not enabled",
        )

    auth = init_saml_auth(request)

    # The IdP returns this as RelayState; it is checked again at the ACS, which the IdP's answer can change
    relay_state = _dashboard_target(request, redirect_to)

    sso_url = auth.login(return_to=relay_state)
    response = RedirectResponse(url=sso_url, status_code=status.HTTP_302_FOUND)
    # The IdP posts back cross-site, so the cookie needs SameSite=None, which browsers only accept with Secure
    response.set_cookie(
        key=LOGIN_STATE_COOKIE,
        value=create_login_state(auth.get_last_request_id()),
        path="/",
        httponly=True,
        secure=True,
        samesite="none",
        max_age=LOGIN_STATE_MINUTES * 60,
    )
    return response


@router.post("/acs")
async def saml_acs(request: Request):
    """Assertion Consumer Service - handles SAML response from IdP.

    Args:
        request: FastAPI request object with SAML response

    Returns:
        Redirect to application with session cookie
    """
    if not is_saml_enabled():
        raise HTTPException(
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            detail="SAML authentication is not enabled",
        )

    # Only a response to a login this browser started is accepted: no unsolicited or replayed responses
    request_id = read_login_state(request.cookies.get(LOGIN_STATE_COOKIE))
    if request_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No SAML login in progress; start at /saml/login",
        )

    # Get POST data
    form_data = await request.form()

    # Map new-style URLs to old-style for SAML validation
    # This allows nginx rewrites from /?acs to /saml/acs to work
    script_name = request.url.path
    if script_name == "/saml/acs":
        script_name = "/"
        query_string = "acs"
    else:
        query_string = ""

    # Prepare request data for python3-saml
    request_data = {
        "https": "on" if request.url.scheme == "https" else "off",
        "http_host": request.url.hostname,
        "server_port": request.url.port or (443 if request.url.scheme == "https" else 80),
        "script_name": script_name,
        "query_string": query_string,
        "get_data": dict(request.query_params),
        "post_data": dict(form_data),
    }

    from onelogin.saml2.auth import OneLogin_Saml2_Auth

    from ..core.saml_auth import load_saml_settings

    saml_settings = load_saml_settings()
    auth = OneLogin_Saml2_Auth(request_data, saml_settings)

    auth.process_response(request_id=request_id)
    errors = auth.get_errors()

    if errors:
        error_reason = auth.get_last_error_reason()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"SAML authentication failed: {error_reason}",
        )

    if not auth.is_authenticated():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="SAML authentication failed",
        )

    if auth.get_last_response_in_response_to() != request_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="SAML response does not answer the login started by this browser",
        )

    # Get user attributes
    attributes = auth.get_attributes()
    nameid = auth.get_nameid()
    session_index = auth.get_session_index()

    # Names only: the values are personal data, the names show which attributes the IdP releases
    logging.getLogger(__name__).info("SAML login accepted; released attributes: %s", sorted(attributes or {}))

    # Extract username from attributes (try common attribute names)
    username = nameid  # Fallback to NameID
    if attributes:
        # Try common username attributes
        username_attrs = (
            attributes.get("uid")
            or attributes.get("urn:oid:0.9.2342.19200300.100.1.1")
            or attributes.get("username")
            or attributes.get("http://schemas.xmlsoap.org/ws/2005/05/identity/claims/name")
        )
        if username_attrs and isinstance(username_attrs, list) and len(username_attrs) > 0:
            username = username_attrs[0]

    # Create user data for session
    user_data = {
        "username": username,
        "attributes": attributes,
        "session_index": session_index,
    }

    # Create JWT session token
    session_token = create_session_token(user_data)

    # Get relay state (redirect URL)
    post_data = request_data.get("post_data", {}) if isinstance(request_data, dict) else {}
    relay_state = post_data.get("RelayState") if isinstance(post_data, dict) else None
    relay_state = _dashboard_target(request, relay_state if isinstance(relay_state, str) else None)

    # Create response with cookie
    response = RedirectResponse(url=relay_state, status_code=status.HTTP_302_FOUND)

    # Security checks for production
    settings = get_settings()
    is_https = request.url.scheme == "https"

    if settings.production_rules_apply() and not is_https:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="SAML authentication requires HTTPS in production environments",
        )

    # Cookie settings: strict in production, permissive in development
    # In development: Don't set samesite (browser defaults to lax for same-site localhost)
    # In production: samesite=lax for security (requires same-site requests)
    cookie_secure = is_https  # Only set secure flag on HTTPS

    response.set_cookie(
        key="session_token",
        value=session_token,
        path="/",
        httponly=True,
        secure=cookie_secure,
        max_age=SESSION_HOURS * 3600,
        samesite="lax",
    )
    response.delete_cookie(key=LOGIN_STATE_COOKIE, path="/", secure=True, httponly=True, samesite="none")

    return response


@router.get("/metadata")
async def saml_metadata(request: Request):
    """Return SAML SP metadata XML.

    Args:
        request: FastAPI request object

    Returns:
        XML metadata document
    """
    if not is_saml_enabled():
        raise HTTPException(
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            detail="SAML authentication is not enabled",
        )

    auth = init_saml_auth(request)
    settings = auth.get_settings()
    metadata = settings.get_sp_metadata()
    errors = settings.validate_metadata(metadata)

    if errors:
        raise server_error(operation="Invalid SAML metadata", error=ValueError(", ".join(errors)))

    return Response(content=metadata, media_type="application/xml")


@router.get("/sls")
@router.post("/sls")
async def saml_sls(request: Request):
    """Single Logout Service - handles logout requests.

    Args:
        request: FastAPI request object

    Returns:
        Redirect response
    """
    if not is_saml_enabled():
        raise HTTPException(
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            detail="SAML authentication is not enabled",
        )

    auth = init_saml_auth(request)

    # For POST requests, get form data
    if request.method == "POST":
        form_data = await request.form()

        # Map new-style URLs to old-style for SAML validation
        script_name = request.url.path
        if script_name == "/saml/sls":
            script_name = "/"
            query_string = "sls"
        else:
            query_string = ""

        request_data = {
            "https": "on" if request.url.scheme == "https" else "off",
            "http_host": request.url.hostname,
            "server_port": request.url.port or (443 if request.url.scheme == "https" else 80),
            "script_name": script_name,
            "query_string": query_string,
            "get_data": dict(request.query_params),
            "post_data": dict(form_data),
        }
        from onelogin.saml2.auth import OneLogin_Saml2_Auth

        from ..core.saml_auth import load_saml_settings

        saml_settings = load_saml_settings()
        auth = OneLogin_Saml2_Auth(request_data, saml_settings)

    # Process logout
    url = auth.process_slo(delete_session_cb=lambda: None)
    errors = auth.get_errors()

    if errors:
        error_reason = auth.get_last_error_reason()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"SAML logout failed: {error_reason}",
        )

    # Clear session cookie
    # Use RelayState for redirect if available, otherwise fall back to url or "/"
    # url, when present, is the IdP's own logout endpoint from the trusted settings
    _end_sessions(request)
    relay_state = request.query_params.get("RelayState")
    redirect_url = url or _dashboard_target(request, relay_state)
    response = RedirectResponse(url=redirect_url, status_code=status.HTTP_302_FOUND)
    response.delete_cookie(key="session_token", path="/")
    response.delete_cookie(key=ADMIN_SESSION_COOKIE, path=ADMIN_SESSION_PATH)

    return response


@router.get("/logout")
async def saml_logout(request: Request, redirect_to: str | None = None):
    """Initiate SAML logout.

    Args:
        request: FastAPI request object
        redirect_to: Optional URL to redirect to after logout

    Returns:
        Redirect to IdP logout or redirect_to URL
    """
    redirect_url = _dashboard_target(request, redirect_to)
    _end_sessions(request)

    if not is_saml_enabled():
        # Just clear cookie and redirect
        response = RedirectResponse(url=redirect_url, status_code=status.HTTP_302_FOUND)
        response.delete_cookie(key="session_token", path="/")
        response.delete_cookie(key=ADMIN_SESSION_COOKIE, path=ADMIN_SESSION_PATH)
        return response

    auth = init_saml_auth(request)

    # Get session index from user's session
    # In a real implementation, you'd retrieve this from the user's session
    slo_url = auth.logout(return_to=redirect_url)

    response = RedirectResponse(url=slo_url, status_code=status.HTTP_302_FOUND)
    response.delete_cookie(key="session_token", path="/")
    response.delete_cookie(key=ADMIN_SESSION_COOKIE, path=ADMIN_SESSION_PATH)

    return response


@router.get("/status")
async def saml_status(_request: Request):
    """Check SAML authentication status.

    Returns:
        SAML configuration status
    """
    return {
        "enabled": is_saml_enabled(),
        "configured": is_saml_enabled(),
    }


@router.get("/me")
async def get_current_user_info(
    current_user: dict = Depends(get_current_user_saml),
    dev_admin: bool | None = None,
):
    """Get current authenticated user information including role.

    Args:
        dev_admin: Optional parameter to force admin mode in development.
                   Only works when SAML is disabled (dev mode).

    Returns:
        User information. ``is_admin`` grants per-user data; ``role`` is "admin", "superadmin" or None,
        and only a superadmin may open the admin panel
    """
    settings = get_settings()

    admin_identity = saml_admin_identity(current_user, settings.is_admin_email, settings.saml_uid_domain)
    compared = saml_admin_candidates(current_user, settings.saml_uid_domain)

    role = settings.get_email_role(admin_identity) if admin_identity else None
    # In dev mode (SAML disabled), the dev_admin parameter decides; it only affects the UI
    if not is_saml_enabled() and dev_admin is not None:
        role = AdminRole.SUPERADMIN if dev_admin else None
    is_admin = role is not None

    return {
        "username": current_user.get("username"),
        # The address that was compared, so a refused user sees what to add to the admin list
        "email": admin_identity or next(iter(compared), None),
        "is_admin": is_admin,
        "role": role,
        "attributes": current_user.get("attributes", {}),
    }
