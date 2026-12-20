"""All direct query transports honor the current execution policy on real SQLite."""

from copy import deepcopy

import pytest

from app.api import create_app
from app.db.connections import ConnectionFactory, DatabaseType
from app.mcp.fastmcp_server import create_nl2sql_server
from app.workflow import query_service
from tests.api_client import authenticated_client


@pytest.fixture
async def policy(monkeypatch):
    config = deepcopy(query_service.get_query_agent_config())
    monkeypatch.setattr(query_service, "get_query_agent_config", lambda: config)
    await ConnectionFactory.create(DatabaseType.SQLITE, {"path": ":memory:"}, "policy")
    try:
        yield config
    finally:
        ConnectionFactory.close("policy")


@pytest.mark.parametrize("permission", ["deny", "ask", None])
async def test_direct_sql_and_mcp_explain_fail_closed(policy, permission):
    permissions = policy.nodes["execute_sql"].permissions
    if permission is None:
        permissions.pop("execute_read_query")
    else:
        permissions["execute_read_query"] = permission
    response = authenticated_client(create_app()).post(
        "/api/v1/execute", json={"database": "policy", "sql": "SELECT 1"}
    )
    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "SQL_PERMISSION_DENIED"

    server = create_nl2sql_server()
    result = await server.call_tool("explain_sql", {"db_id": "policy", "sql": "SELECT 1"})
    assert result.structured_content["error_code"] == "SQL_PERMISSION_DENIED"
    assert result.structured_content["http_status"] == 403
    assert result.structured_content["raw_plan"] == ""


async def test_direct_sql_and_mcp_explain_share_policy_limit(policy):
    policy.constraints.max_result_rows = 1
    sql = "SELECT 1 UNION ALL SELECT 2"
    response = authenticated_client(create_app()).post(
        "/api/v1/execute", json={"database": "policy", "sql": sql, "max_rows": 100}
    )
    assert response.status_code == 200
    assert response.json()["rows"] == [[1]]
    assert response.json()["truncated"] is True
    server = create_nl2sql_server()
    result = await server.call_tool("explain_sql", {"db_id": "policy", "sql": sql})
    assert len(result.structured_content["raw_plan"].splitlines()) == 1
    assert result.structured_content["truncated"] is True


async def test_direct_sql_configuration_failures_are_redacted(policy, monkeypatch):
    def invalid():
        raise ValueError("private configuration details")

    monkeypatch.setattr(query_service, "get_query_agent_config", invalid)
    response = authenticated_client(create_app()).post(
        "/api/v1/execute", json={"database": "policy", "sql": "SELECT 1"}
    )
    assert response.status_code == 403
    assert "private configuration" not in response.text


async def test_mcp_schema_failures_do_not_disclose_driver_diagnostics(monkeypatch):
    import json

    from app.mcp import fastmcp_server

    async def failed_schema(db_id):
        raise RuntimeError("private driver diagnostics")

    monkeypatch.setattr(fastmcp_server, "_get_schema", failed_schema)
    server = create_nl2sql_server()
    for name, args in (
        ("search_schema", {"keywords": ["id"]}),
        ("validate_sql", {"sql": "SELECT 1"}),
    ):
        response = await server.call_tool(name, {**args, "db_id": "fixture"})
        data = response.structured_content
        assert data.get("error") or data.get("errors")
        assert "private driver" not in str(data)
    resource = await server.read_resource("nlsql://schema/fixture")
    data = json.loads(resource.contents[0].content)
    assert data["error"] and "private driver" not in str(data)
