"""Compare the full OpenAPI access surface with actual in-process ASGI responses."""

import re

import httpx

from app.api import create_app
from app.auth.access import _TENANT_ROUTES
from app.auth.security import create_access_token
from app.config.settings import settings

PUBLIC = {
    ("GET", "/health"),
    ("GET", "/health/ready"),
    ("POST", "/api/v1/auth/login"),
    ("POST", "/api/v1/auth/register"),
}


async def test_registered_routes_enforce_bearer_and_workspace_permissions(monkeypatch):
    monkeypatch.setattr(settings, "admin_user_ids", [1])
    monkeypatch.setattr(settings, "tenant_admin_user_ids", {2: [3]})
    monkeypatch.setattr(settings, "shared_worker_release", "")
    app = create_app()
    operations = {
        (method.upper(), path): operation
        for path, methods in app.openapi()["paths"].items()
        for method, operation in methods.items()
    }
    assert {key for key, op in operations.items() if not op.get("security")} == PUBLIC
    tenant_routes = {
        (method, "/api/v1" + path)
        for method, paths in _TENANT_ROUTES.items()
        for path in paths
    }
    assert tenant_routes <= operations.keys()
    account = {"Authorization": f"Bearer {create_access_token(2, 'account')}"}
    tenant = {"Authorization": f"Bearer {create_access_token(3, 'tenant', 2)}"}
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        for (method, template), op in operations.items():
            if (method, template) in PUBLIC:
                continue
            assert {"HTTPBearer": []} in op["security"], template
            path = re.sub(r"\{[^}]+\}", "fixture", template)
            unauthenticated = await client.request(method, path)
            assert unauthenticated.status_code == 401, (method, template)
            if template.startswith("/api/v1/auth/"):
                continue
            ordinary = await client.request(method, path, headers=account)
            assert ordinary.status_code == 403, (method, template)
            if (method, template) not in tenant_routes:
                scoped = await client.request(method, path, headers=tenant)
                assert scoped.status_code == 403, (method, template)
