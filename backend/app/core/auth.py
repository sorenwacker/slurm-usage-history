from fastapi import HTTPException, Security, status
from fastapi.security import APIKeyHeader

from ..db.clusters import get_cluster_db

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


async def verify_api_key(api_key: str = Security(api_key_header)) -> str:
    """Verify API key from request header.

    Only per-cluster keys from the cluster database are accepted.

    Args:
        api_key: API key from X-API-Key header

    Returns:
        The cluster name associated with the API key

    Raises:
        HTTPException: If API key is invalid or missing
    """
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing API Key",
        )

    db = get_cluster_db()
    cluster_name = db.verify_api_key(api_key)

    if cluster_name:
        return cluster_name

    if not db.has_active_api_keys():
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="No API keys configured on server",
        )

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid API Key",
    )
