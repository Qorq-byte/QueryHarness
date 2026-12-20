"""The workbench uses the same verified identity as protected REST routes."""

import re
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.api import create_app
from app.auth import access
from app.auth.security import create_access_token
from app.config.settings import settings
from app.harness.worker_bootstrap import mutable_request_allowed


@pytest.mark.parametrize(
    ("user_id", "tenant_id", "shared_worker", "access", "route_status"),
    [
        (1, 1, False, "system", 200),
        (2, 2, False, "tenant", 200),
        (3, 2, False, "account", 403),
        (2, 2, True, "account", 403),
        (4, 3, False, "account", 403),
    ],
)
def test_workspace_access_matches_operator_gate(
    auth_token_states, monkeypatch, user_id, tenant_id, shared_worker, access, route_status,
):
    auth_token_states[user_id] = (tenant_id, 0)
    monkeypatch.setattr(settings, "admin_user_ids", [1, 4])
    monkeypatch.setattr(settings, "tenant_admin_user_ids", {2: [2], 3: [3]})
    monkeypatch.setattr(settings, "shared_worker_release", "fixture" if shared_worker else "")
    client = TestClient(create_app())
    endpoint = "/api/v1/auth/workspace"
    assert client.get(endpoint).status_code == 401
    expired = create_access_token(user_id, "fixture", tenant_id, token_version=1)
    assert client.get(endpoint, headers={"Authorization": f"Bearer {expired}"}).status_code == 401
    headers = {"Authorization": f"Bearer {create_access_token(user_id, 'fixture', tenant_id)}"}
    session = client.get(endpoint, headers=headers)
    assert session.headers["cache-control"] == "no-store"
    assert session.json() == {
        "id": user_id, "tenant_id": tenant_id, "username": "fixture", "access": access,
    }
    assert client.get("/api/v1/databases", headers=headers).status_code == route_status


@pytest.mark.parametrize("user_id,tenant_id,role", [(1, 1, "system"), (3, 2, "tenant")])
def test_shared_workspace_projects_maintenance_for_each_operator(
    monkeypatch, user_id, tenant_id, role,
):
    async def verify_snapshot():
        return None

    runtime = SimpleNamespace(
        ready=True, tenant_snapshots={2: object()}, verify_configuration=verify_snapshot,
    )
    monkeypatch.setattr(access, "current_shared_runtime", lambda: runtime)
    monkeypatch.setattr(settings, "admin_user_ids", [1])
    monkeypatch.setattr(settings, "tenant_admin_user_ids", {2: [3]})
    monkeypatch.setattr(settings, "shared_worker_release", "fixture")
    token = create_access_token(user_id, "operator", tenant_id)
    client = TestClient(create_app(), headers={"Authorization": f"Bearer {token}"})
    workspace = client.get("/api/v1/auth/workspace")
    assert workspace.headers["cache-control"] == "no-store"
    assert workspace.json() == {
        "id": user_id, "tenant_id": tenant_id, "username": "operator", "access": role,
        "configuration_read_only": True,
    }
    assert client.get("/api/v1/databases").status_code == 200
    blocked = client.put("/api/v1/settings/llm", json={})
    assert blocked.status_code == 409
    assert blocked.json()["detail"]["code"] == "OFFLINE_MAINTENANCE_REQUIRED"
    assert "维护" in blocked.json()["detail"]["message"]


def test_system_maintenance_errors_preserve_read_operations_and_auth_boundaries(monkeypatch):
    monkeypatch.setattr(settings, "admin_user_ids", [1])
    monkeypatch.setattr(settings, "shared_worker_release", "fixture")
    app = create_app()
    token = create_access_token(1, "operator")
    client = TestClient(app, headers={"Authorization": f"Bearer {token}"})
    blocked = set()
    for template, operations in app.openapi()["paths"].items():
        if not template.startswith("/api/v1/") or template.startswith("/api/v1/auth/"):
            continue
        path = re.sub(r"\{[^}]+\}", "fixture", template.replace("{version_number}", "1"))
        for method in operations:
            if mutable_request_allowed(method.upper(), path):
                continue
            result = client.request(method, path, json={})
            assert result.status_code == 409, (method, path)
            assert result.json()["detail"]["code"] == "OFFLINE_MAINTENANCE_REQUIRED"
            assert "维护" in result.json()["detail"]["message"]
            blocked.add((method, template))
    assert ("post", "/api/v1/domains/detect") in blocked
    assert ("post", "/api/v1/mcp/servers/{name}/health") in blocked
    assert ("post", "/api/v1/workflows/simulate") in blocked
    validation = client.post("/api/v1/sql/validate", json={"sql": "SELECT 1"})
    assert validation.status_code == 200 and validation.json()["status"] == "valid"
    account = create_access_token(2, "account")
    identity = {"Authorization": f"Bearer {account}"}
    profile = client.get("/api/v1/auth/workspace", headers=identity)
    assert profile.status_code == 200 and profile.json()["access"] == "account"
    assert "configuration_read_only" not in profile.json()
    assert client.post("/api/v1/feedback", headers=identity, json={}).status_code == 403
    anonymous = client.post("/api/v1/feedback", headers={"Authorization": ""}, json={})
    assert anonymous.status_code == 401
