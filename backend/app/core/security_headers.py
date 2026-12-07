"""Response headers and the API docs switch; see docs/user-guide/configuration.md, Security Best Practices."""

from typing import TypedDict

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from .config import Settings

# The built frontend has no inline scripts and no eval; Plotly inserts <style> elements and React sets style
# attributes, hence 'unsafe-inline' for styles only. data: and blob: images are the CSS icons and chart export.
CONTENT_SECURITY_POLICY = "; ".join(
    [
        "default-src 'self'",
        "script-src 'self'",
        "style-src 'self' 'unsafe-inline'",
        "img-src 'self' data: blob:",
        "font-src 'self' data:",
        "connect-src 'self'",
        "object-src 'none'",
        "base-uri 'self'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    ]
)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Adds the Content-Security-Policy to every response."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = CONTENT_SECURITY_POLICY
        return response


class ApiDocsUrls(TypedDict):
    """FastAPI's docs keyword arguments; None turns a route off."""

    docs_url: str | None
    redoc_url: str | None
    openapi_url: str | None


def api_docs_urls(settings: Settings) -> ApiDocsUrls:
    """FastAPI's docs routes: off under production rules, because the schema lists every admin route.

    Args:
        settings: The dashboard settings

    Returns:
        Keyword arguments for ``FastAPI(...)``
    """
    if settings.production_rules_apply():
        return {"docs_url": None, "redoc_url": None, "openapi_url": None}
    return {"docs_url": "/docs", "redoc_url": "/redoc", "openapi_url": "/openapi.json"}
