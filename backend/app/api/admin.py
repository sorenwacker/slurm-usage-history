"""Admin API endpoints for cluster and API key management."""

import logging
from datetime import datetime, timedelta
from pathlib import Path

import yaml
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from ..config import default_cluster_config_path, get_cluster_config
from ..core.admin_auth import (
    ACCESS_TOKEN_EXPIRE_MINUTES,
    ADMIN_SESSION_COOKIE,
    ADMIN_SESSION_PATH,
    DEVELOPMENT_ADMIN,
    create_access_token,
    development_without_saml,
    get_current_superadmin,
)
from ..core.config import get_settings
from ..core.errors import server_error
from ..datastore_singleton import get_datastore
from ..db.clusters import ClusterArchivedError, get_cluster_db
from ..models.admin_models import (
    AdminLoginResponse,
    AdminRole,
    APIKeyRotateRequest,
    APIKeyRotateResponse,
    ClusterCreate,
    ClusterListResponse,
    ClusterResponse,
    ClusterUpdate,
    DefaultClusterRequest,
)
from ..services.cluster_config_store import ClusterConfigStore

logger = logging.getLogger(__name__)

router = APIRouter()


def find_existing_data_directory(cluster_name: str) -> str | None:
    """Check if a data directory exists for this cluster (case-insensitive).

    Returns the actual directory name if found, None otherwise.
    """
    settings = get_settings()
    data_path = Path(settings.data_path)

    if not data_path.exists():
        return None

    # Check for exact match first
    exact_match = data_path / cluster_name
    if exact_match.exists() and exact_match.is_dir():
        return cluster_name

    # Check for case-insensitive match
    cluster_lower = cluster_name.lower()
    for item in data_path.iterdir():
        if item.is_dir() and item.name.lower() == cluster_lower:
            return item.name

    return None


def ensure_cluster_yaml_config(
    cluster_name: str, description: str | None = None, contact_email: str | None = None, location: str | None = None
) -> None:
    """Ensure cluster has configuration in clusters.yaml.

    Creates a default configuration if it doesn't exist.

    Args:
        cluster_name: Name of the cluster
        description: Optional description
        contact_email: Optional contact email
        location: Optional location
    """
    config_file = default_cluster_config_path()
    config_file.parent.mkdir(parents=True, exist_ok=True)

    # Load existing config or create new
    if config_file.exists():
        with open(config_file) as f:
            config = yaml.safe_load(f) or {}
    else:
        config = {"clusters": {}, "settings": {}}

    # Ensure structure exists
    if "clusters" not in config:
        config["clusters"] = {}
    if "settings" not in config:
        config["settings"] = {}

    # Check if cluster already exists
    if cluster_name in config["clusters"]:
        logger.info(f"Cluster {cluster_name} already exists in YAML config")
        return

    # Create default configuration
    config["clusters"][cluster_name] = {
        "display_name": cluster_name,
        "description": description or f"{cluster_name} Cluster",
        "metadata": {"location": location or "Unknown", "contact": contact_email or "admin@example.com"},
        "node_labels": {},
        "account_labels": {},
        "partition_labels": {},
    }

    # Ensure default settings exist
    if not config["settings"]:
        config["settings"] = {"default_node_type": "cpu", "case_sensitive": False, "auto_generate_labels": True}

    # Write back to file
    with open(config_file, "w") as f:
        yaml.dump(config, f, default_flow_style=False, sort_keys=False, indent=2)

    logger.info(f"Created YAML configuration for cluster: {cluster_name}")


@router.get("/saml-token", response_model=AdminLoginResponse)
async def get_admin_token_from_saml(request: Request, response: Response):
    """Issue an admin panel token to a SAML user who holds the superadmin role.

    Admins without the superadmin role are refused: the admin panel is for superadmins only.

    In development with SAML off, where every page is public, every visitor gets a superadmin token.

    The token is set as the admin_session cookie (HttpOnly, SameSite=Strict) and never returned in the body.
    """
    if development_without_saml():
        return _admin_token(request, response, DEVELOPMENT_ADMIN, email=None)

    from ..core.saml_auth import get_current_user_saml, saml_admin_identity

    try:
        # Get user data from SAML session cookie using the existing dependency
        session_token = request.cookies.get("session_token")
        user_data = await get_current_user_saml(session_token=session_token)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated via SAML",
        ) from e

    current = get_settings()
    email = saml_admin_identity(user_data, current.is_admin_email, current.saml_uid_domain)

    if email is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User does not have admin privileges",
        )
    if get_settings().get_email_role(email) is not AdminRole.SUPERADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="The admin panel requires the superadmin role",
        )

    # The subject is the admin email so that verify_token can check it against the admin lists
    return _admin_token(request, response, email, email=email)


def _admin_token(request: Request, response: Response, subject: str, email: str | None) -> AdminLoginResponse:
    """Set a superadmin token as the admin_session cookie; verify_token checks the subject's role on every request."""
    access_token = create_access_token(
        data={"sub": subject}, expires_delta=timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    response.set_cookie(
        key=ADMIN_SESSION_COOKIE,
        value=access_token,
        path=ADMIN_SESSION_PATH,
        max_age=ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        httponly=True,
        secure=request.url.scheme == "https",
        samesite="strict",
    )
    return AdminLoginResponse(
        expires_in=ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        role=AdminRole.SUPERADMIN,
        email=email,
    )


def _cluster_response(cluster: dict, last_config_sync: datetime | None = None) -> ClusterResponse:
    """The admin panel's view of a cluster record; the full API key is present only in the response that issued it."""
    return ClusterResponse(
        id=cluster["id"],
        name=cluster["name"],
        description=cluster.get("description"),
        contact_email=cluster.get("contact_email"),
        location=cluster.get("location"),
        api_key=cluster.get("api_key"),
        api_key_prefix=cluster.get("api_key_prefix", ""),
        api_key_created=cluster["api_key_created"],
        active=cluster["active"],
        archived=cluster.get("archived", False),
        last_config_sync=last_config_sync,
        created_at=cluster["created_at"],
        updated_at=cluster["updated_at"],
        last_submission=cluster.get("last_submission"),
        total_jobs_submitted=cluster.get("total_jobs_submitted", 0),
        deploy_key_created=cluster.get("deploy_key_created"),
        deploy_key_expires_at=cluster.get("deploy_key_expires_at"),
        deploy_key_used=cluster.get("deploy_key_used"),
        deploy_key_used_at=cluster.get("deploy_key_used_at"),
        deploy_key_used_from_ip=cluster.get("deploy_key_used_from_ip"),
    )


def _refresh_cluster_selector() -> None:
    """Reload the datastore metadata, so a cluster shown or hidden by a status change appears at once."""
    get_datastore().load_data()


def _conflict(error: ClusterArchivedError) -> HTTPException:
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error))


@router.get("/session")
async def get_admin_session(_admin: str = Depends(get_current_superadmin)) -> dict:
    """Whether the browser holds a valid admin session; the page cannot read the HttpOnly cookie itself."""
    return {"role": AdminRole.SUPERADMIN.value}


@router.get("/clusters", response_model=ClusterListResponse)
async def list_clusters(_admin: str = Depends(get_current_superadmin)):
    """List all clusters.

    Requires admin authentication.
    """
    db = get_cluster_db()
    clusters = db.get_all_clusters()
    config = ClusterConfigStore(get_cluster_config().config_path).read().get("clusters") or {}

    def last_sync(name: str) -> datetime | None:
        # YAML gives an unquoted ISO timestamp as a datetime and a quoted one as a string
        value = ((config.get(name) or {}).get("metadata") or {}).get("last_hardware_sync")
        return datetime.fromisoformat(value) if isinstance(value, str) else value

    cluster_responses = [_cluster_response(c, last_sync(c["name"])) for c in clusters]

    return ClusterListResponse(
        clusters=cluster_responses, total=len(cluster_responses), default_cluster_id=db.default_cluster_id()
    )


@router.post("/clusters", response_model=ClusterResponse, status_code=status.HTTP_201_CREATED)
async def create_cluster(
    request: ClusterCreate,
    _admin: str = Depends(get_current_superadmin),
):
    """Create a new cluster and generate API key.

    If a data directory already exists for this cluster (case-insensitive match),
    the cluster name will automatically match the existing directory's case.

    Requires admin authentication.
    """
    db = get_cluster_db()

    # Check for existing data directory and match its case
    existing_dir = find_existing_data_directory(request.name)
    cluster_name = existing_dir if existing_dir else request.name

    # Warn if case was changed
    if existing_dir and existing_dir != request.name:
        # Log the case correction
        import logging

        logger = logging.getLogger(__name__)
        logger.info(
            f"Cluster name corrected from '{request.name}' to '{existing_dir}' to match existing data directory"
        )

    if db.get_cluster_by_name(cluster_name):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cluster with name '{cluster_name}' already exists",
        )

    # Write the YAML entry first: if the config file is not writable the
    # request fails before any record exists, instead of leaving a cluster
    # with an API key but no configuration.
    try:
        ensure_cluster_yaml_config(
            cluster_name=cluster_name,
            description=request.description,
            contact_email=request.contact_email,
            location=request.location,
        )
    except OSError as e:
        raise server_error(operation="Cannot write cluster configuration", error=e) from e

    try:
        cluster = db.create_cluster(
            name=cluster_name,
            description=request.description,
            contact_email=request.contact_email,
            location=request.location,
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        ) from e

    return _cluster_response(cluster)


@router.get("/clusters/{cluster_id}", response_model=ClusterResponse)
async def get_cluster(
    cluster_id: str,
    _admin: str = Depends(get_current_superadmin),
):
    """Get cluster details by ID.

    Requires admin authentication.
    """
    db = get_cluster_db()
    cluster = db.get_cluster(cluster_id)

    if not cluster:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Cluster not found",
        )

    return _cluster_response(cluster)


@router.patch("/clusters/{cluster_id}", response_model=ClusterResponse)
async def update_cluster(
    cluster_id: str,
    request: ClusterUpdate,
    _admin: str = Depends(get_current_superadmin),
):
    """Update cluster information.

    Requires admin authentication.
    """
    db = get_cluster_db()

    try:
        cluster = db.update_cluster(
            cluster_id=cluster_id,
            description=request.description,
            contact_email=request.contact_email,
            location=request.location,
            active=request.active,
        )
    except ClusterArchivedError as e:
        raise _conflict(e) from e

    if not cluster:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Cluster not found",
        )
    if request.active is not None:
        _refresh_cluster_selector()

    return _cluster_response(cluster)


@router.post("/clusters/{cluster_id}/archive", response_model=ClusterResponse)
async def archive_cluster(cluster_id: str, admin: str = Depends(get_current_superadmin)):
    """Archive a decommissioned cluster: its keys are deleted and its history stays visible.

    Raises:
        HTTPException: 404 for an unknown cluster, 409 if it is already archived
    """
    try:
        cluster = get_cluster_db().archive_cluster(cluster_id)
    except ClusterArchivedError as e:
        raise _conflict(e) from e
    if not cluster:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cluster not found")
    logger.info(f"Cluster {cluster_id} archived by {admin}")
    _refresh_cluster_selector()
    return _cluster_response(cluster)


@router.post("/clusters/{cluster_id}/restore", response_model=ClusterResponse)
async def restore_cluster(cluster_id: str, admin: str = Depends(get_current_superadmin)):
    """Make an archived cluster active again, without a key.

    Raises:
        HTTPException: 404 for an unknown cluster, 409 if it is not archived
    """
    try:
        cluster = get_cluster_db().restore_cluster(cluster_id)
    except ClusterArchivedError as e:
        raise _conflict(e) from e
    if not cluster:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cluster not found")
    logger.info(f"Cluster {cluster_id} restored by {admin}")
    _refresh_cluster_selector()
    return _cluster_response(cluster)


@router.put("/default-cluster")
async def set_default_cluster(request: DefaultClusterRequest, admin: str = Depends(get_current_superadmin)) -> dict:
    """Set the cluster the dashboard opens on, or clear it with a null cluster_id.

    Raises:
        HTTPException: 404 for an unknown cluster
    """
    if not get_cluster_db().set_default_cluster(request.cluster_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cluster not found")
    logger.info(f"Default cluster set to {request.cluster_id} by {admin}")
    return {"default_cluster_id": request.cluster_id}


@router.delete("/clusters/{cluster_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_cluster(
    cluster_id: str,
    _admin: str = Depends(get_current_superadmin),
):
    """Delete a cluster.

    Requires admin authentication.
    """
    db = get_cluster_db()

    success = db.delete_cluster(cluster_id)

    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Cluster not found",
        )

    return


@router.post("/clusters/rotate-key", response_model=APIKeyRotateResponse)
async def rotate_api_key(
    request: APIKeyRotateRequest,
    _admin: str = Depends(get_current_superadmin),
):
    """Rotate API key for a cluster.

    Generates a new API key and invalidates the old one.
    Requires admin authentication.
    """
    db = get_cluster_db()

    try:
        new_key = db.rotate_api_key(request.cluster_id)
    except ClusterArchivedError as e:
        raise _conflict(e) from e

    if not new_key:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Cluster not found",
        )

    return APIKeyRotateResponse(
        cluster_id=request.cluster_id,
        new_api_key=new_key,
        message="API key rotated successfully. Update cluster configuration with new key.",
    )


@router.get("/admin-emails")
async def get_admin_emails(_admin: str = Depends(get_current_superadmin)):
    """Get current admin and superadmin email lists.

    Reads from database first, falls back to environment variables.
    Requires admin authentication.
    """
    admin_emails, superadmin_emails = get_cluster_db().get_admin_emails()

    # Fall back to environment variables if database doesn't have them
    if not admin_emails and not superadmin_emails:
        settings = get_settings()
        if settings.admin_emails:
            admin_emails = [email.strip() for email in settings.admin_emails.split(",") if email.strip()]
        if settings.superadmin_emails:
            superadmin_emails = [email.strip() for email in settings.superadmin_emails.split(",") if email.strip()]

    return {
        "admin_emails": admin_emails,
        "superadmin_emails": superadmin_emails,
    }


@router.post("/clusters/{cluster_id}/deploy-key")
async def generate_deploy_key(cluster_id: str, admin: str = Depends(get_current_superadmin)):
    """Generate a one-time deployment key for a cluster.

    The deploy key can be used once to fetch the actual API key.
    Expires after 7 days.
    Requires admin authentication.
    """
    cluster_db = get_cluster_db()

    try:
        deploy_key = cluster_db.generate_deploy_key(cluster_id, expires_days=7)
    except ClusterArchivedError as e:
        raise _conflict(e) from e

    if not deploy_key:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Cluster not found",
        )

    logger.info(f"Deploy key generated for cluster {cluster_id} by {admin}")

    return {
        "status": "success",
        "deploy_key": deploy_key,
        "message": "Deploy key generated. This key expires in 7 days and can only be used once.",
    }


@router.get("/clusters/{cluster_id}/deploy-key-status")
async def get_deploy_key_status(cluster_id: str, _admin: str = Depends(get_current_superadmin)):
    """Get the status of the deploy key for a cluster.

    Returns information about whether the key was used, when, from what IP, and expiration.
    Requires admin authentication.
    """
    cluster_db = get_cluster_db()
    cluster = cluster_db.get_cluster(cluster_id)

    if not cluster:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Cluster not found",
        )

    from datetime import datetime

    deploy_key_exists = cluster.get("deploy_key_hash") is not None
    deploy_key_used = cluster.get("deploy_key_used", False)
    deploy_key_created = cluster.get("deploy_key_created")
    deploy_key_used_at = cluster.get("deploy_key_used_at")
    deploy_key_used_from_ip = cluster.get("deploy_key_used_from_ip")
    deploy_key_expires_at = cluster.get("deploy_key_expires_at")

    # Check if expired
    is_expired = False
    if deploy_key_expires_at:
        expires_dt = datetime.fromisoformat(deploy_key_expires_at)
        is_expired = datetime.utcnow() > expires_dt

    # Determine validity
    is_valid = deploy_key_exists and not deploy_key_used and not is_expired

    return {
        "cluster_id": cluster_id,
        "cluster_name": cluster["name"],
        "deploy_key_exists": deploy_key_exists,
        "deploy_key_used": deploy_key_used,
        "deploy_key_created": deploy_key_created,
        "deploy_key_expires_at": deploy_key_expires_at,
        "deploy_key_used_at": deploy_key_used_at,
        "deploy_key_used_from_ip": deploy_key_used_from_ip,
        "is_expired": is_expired,
        "is_valid": is_valid,
    }


@router.post("/admin-emails")
async def update_admin_emails(
    admin_emails: list[str],
    superadmin_emails: list[str],
    admin: str = Depends(get_current_superadmin),
):
    """Update admin and superadmin email lists.

    Stores admin emails in the database.
    Requires admin authentication.
    """
    get_cluster_db().set_admin_emails(admin_emails, superadmin_emails)

    logger.info(f"Admin emails updated by {admin}: {len(admin_emails)} admins, {len(superadmin_emails)} superadmins")

    return {
        "status": "success",
        "message": "Admin emails updated successfully",
        "admin_emails": admin_emails,
        "superadmin_emails": superadmin_emails,
    }
