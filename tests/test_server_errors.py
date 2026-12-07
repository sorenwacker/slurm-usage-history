"""A server error returns only the name of the failed operation; the exception goes to the error log."""

import ast
import logging
from pathlib import Path

from backend.app.api import dashboard as dashboard_api
from backend.app.core.errors import server_error
from backend.app.core.saml_auth import get_current_user_saml
from fastapi import FastAPI
from fastapi.testclient import TestClient

BACKEND = Path(__file__).parents[1] / "backend" / "app"
HELPER = BACKEND / "core" / "errors.py"
SECRET_DETAIL = "/srv/private/clusters.json is unreadable"


def _is_500(node: ast.expr) -> bool:
    if isinstance(node, ast.Constant):
        return node.value == 500
    return isinstance(node, ast.Attribute) and node.attr == "HTTP_500_INTERNAL_SERVER_ERROR"


def _http_exceptions(tree: ast.AST):
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func
            name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
            if name == "HTTPException":
                yield node


def test_only_the_helper_builds_a_500_response():
    offenders = []
    for path in sorted(BACKEND.rglob("*.py")):
        if path == HELPER:
            continue
        for call in _http_exceptions(ast.parse(path.read_text())):
            status = next(
                (k.value for k in call.keywords if k.arg == "status_code"), call.args[0] if call.args else None
            )
            if status is not None and _is_500(status):
                offenders.append(f"{path.relative_to(BACKEND)}:{call.lineno}")

    assert offenders == []


def test_no_response_carries_a_traceback():
    offenders = []
    for path in sorted(BACKEND.rglob("*.py")):
        for call in _http_exceptions(ast.parse(path.read_text())):
            if "format_exc" in ast.unparse(call):
                offenders.append(f"{path.relative_to(BACKEND)}:{call.lineno}")

    assert offenders == []


def test_the_helper_names_the_operation_and_logs_the_exception(caplog):
    error = RuntimeError(SECRET_DETAIL)

    with caplog.at_level(logging.ERROR):
        exception = server_error("Error generating charts", error)

    assert exception.status_code == 500
    assert exception.detail == "Error generating charts"
    assert SECRET_DETAIL in caplog.text


class _Broken:
    def get_hostnames(self):
        raise RuntimeError(SECRET_DETAIL)


def test_a_failing_endpoint_returns_no_exception_text(monkeypatch):
    monkeypatch.setattr(dashboard_api, "get_datastore", _Broken)
    app = FastAPI()
    app.include_router(dashboard_api.router, prefix="/api/dashboard")
    app.dependency_overrides[get_current_user_saml] = lambda: None

    response = TestClient(app).get("/api/dashboard/metadata")

    assert response.status_code == 500
    assert response.json() == {"detail": "Error fetching metadata"}
