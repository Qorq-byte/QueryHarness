"""The web catalog is local and its state must agree with its durable flags."""

import json
from pathlib import Path

import pytest

from app.api import create_app, mcp_api
from app.config.settings import settings
from app.db.connections import ConnectionFactory, DatabaseType
from app.mcp import local_catalog
from app.mcp.fastmcp_client import mcp_client_manager
from app.mcp.registry import MCPServerRegistry, mcp_registry
from app.models.mcp import MCPResourceDef, MCPServerConfig, MCPToolDef
from tests.api_client import authenticated_client

BASE = "/api/v1/mcp"
SERVERS = BASE + "/servers"
DB = SERVERS + "/Database MCP Server"
EXECUTE = BASE + "/tools/execute_read_query/call"


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(mcp_api, "_STOPPED_SERVERS_FILE", tmp_path / "state" / "stopped.json")
    monkeypatch.setattr(MCPServerRegistry, "_servers", {})
    monkeypatch.setattr(ConnectionFactory, "_connections", {})
    monkeypatch.setattr(ConnectionFactory, "_infos", {})
    monkeypatch.setattr(ConnectionFactory, "_offload_connections", {})
    for server in local_catalog.BUILTINS:
        monkeypatch.setattr(server, "status", "active")
        monkeypatch.setattr(server, "last_health_check", None)
    return authenticated_client(create_app())


def test_empty_catalog_and_metadata_registration_never_probe_remote_hosts(client, monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail("Catalog metadata cannot create a transport")

    monkeypatch.setattr(mcp_client_manager, "connect", unexpected)
    monkeypatch.setattr(mcp_client_manager, "register_server", unexpected)
    assert client.get(SERVERS).json() == {
        "servers": [], "total": 0, "scope": "local_catalog", "configuration_read_only": False
    }
    assert client.post(DB + "/start").status_code == 404
    for name in ("   ", "..", "a/b"):
        assert client.post(SERVERS + "/register", json={"name": name}).status_code == 422
    reserved = {"name": "Database MCP Server"}
    assert client.post(SERVERS + "/register", json=reserved).status_code == 409
    request = {"name": "Example", "host": "local.invalid", "server_type": "database"}
    registered = client.post(SERVERS + "/register", json=request)
    assert registered.status_code == 201
    assert registered.json()["registration_scope"] == "process"
    assert registered.json()["kind"] == "external"
    assert client.post(SERVERS + "/register", json=request).status_code == 409
    health = client.post(SERVERS + "/Example/health").json()
    assert health["status"] == "error" and health["message"]
    assert health["remote_checked"] is False and health["check_scope"] == "local_catalog"
    assert client.post(SERVERS + "/Example/stop").json()["enabled"] is False
    assert client.delete(SERVERS + "/Example").status_code == 200
    assert client.get(SERVERS).json()["total"] == 0
    assert json.loads(mcp_api._STOPPED_SERVERS_FILE.read_text()) == []


def test_unknown_or_unbound_capabilities_never_succeed(client):
    mcp_registry.register(MCPServerConfig(
        name="metadata", server_type="database",
        tools=[MCPToolDef(name="execute_read_query", description="example")],
        resources=[MCPResourceDef(uri="schemas://{db_id}/tables", description="example")],
    ))
    assert client.post(EXECUTE, json={"arguments": {"sql": "SELECT 1"}}).status_code == 501
    uri = BASE + "/resources/schemas://fixture/tables"
    assert client.get(uri).status_code == 501
    assert client.get(uri[:-2]).status_code == 404
    assert client.post(BASE + "/tools/unknown/call", json={}).status_code == 404
    mcp_registry.register(local_catalog.db_mcp_config)
    assert client.post(EXECUTE, json={}).status_code == 409
    assert client.get(uri).status_code == 409


def test_durable_stop_and_start_controls_metadata_health_and_execution(client):
    mcp_registry.register(local_catalog.db_mcp_config)
    details = client.get(DB).json()
    assert details["kind"] == "builtin" and details["enabled"]
    assert details["catalog_status"] == "registered" and details["remote_checked"] is False
    assert details["tools"] == client.get(DB + "/tools").json()["tools"]
    assert details["resources"] == client.get(DB + "/resources").json()["resources"]
    assert all(item["implemented"] for item in details["tools"] + details["resources"])
    assert "db_id" in details["tools"][0]["input_schema"]["properties"]
    assert client.post(DB + "/health").json()["status"] == "error"
    assert client.delete(DB).status_code == 409
    stopped = client.post(DB + "/stop")
    assert stopped.json()["status"] == "stopped" and stopped.json()["enabled"] is False
    assert json.loads(mcp_api._STOPPED_SERVERS_FILE.read_text()) == ["Database MCP Server"]
    # Simulate fresh in-memory registration while the persisted disable remains.
    local_catalog.db_mcp_config.status = "active"
    assert client.get(DB).json()["catalog_status"] == "disabled"
    assert client.post(DB + "/health").json()["status"] == "inactive"
    assert client.post(EXECUTE, json={}).status_code == 409
    assert client.get(BASE + "/resources/schemas://fixture/tables").status_code == 409
    started = client.post(DB + "/start")
    assert started.json()["status"] == "started" and started.json()["enabled"] is True
    assert json.loads(mcp_api._STOPPED_SERVERS_FILE.read_text()) == []
    assert client.get(SERVERS).json()["servers"][0]["status"] == "running"


def test_write_failure_and_corrupt_state_fail_closed(client, monkeypatch):
    mcp_registry.register(local_catalog.db_mcp_config)
    client.post(DB + "/stop").raise_for_status()
    path = mcp_api._STOPPED_SERVERS_FILE

    def failure(*args):
        raise OSError("private path")

    monkeypatch.setattr(Path, "replace", failure)
    response = client.post(DB + "/start")
    assert response.status_code == 503 and "private path" not in response.text
    assert client.get(DB).json()["enabled"] is False
    assert not list(path.parent.glob(".mcp-*"))
    path.write_text("broken JSON", encoding="utf-8")
    assert client.post(EXECUTE, json={}).status_code == 503
    assert client.get(SERVERS).status_code == 503


async def test_local_database_tools_and_resources_use_sqlite_and_read_policy(
    client, test_sqlite_db,
):
    mcp_registry.register(local_catalog.db_mcp_config)
    await ConnectionFactory.create(DatabaseType.SQLITE, {"path": test_sqlite_db}, "fixture")
    try:
        health = client.post(DB + "/health").json()
        assert health["status"] == "active" and health["check_scope"] == "local_catalog"
        assert health["message"] and health["remote_checked"] is False
        args = {"db_id": "fixture", "sql": "SELECT id FROM users ORDER BY id", "max_rows": 1}
        response = client.post(EXECUTE, json={"arguments": args}).json()
        assert response["status"] == "ok"
        assert response["result"]["rows"] == [[1]] and response["result"]["truncated"]
        blocked = client.post(EXECUTE, json={"arguments": {**args, "sql": "DELETE FROM users"}})
        assert blocked.json()["status"] == "error"
        assert client.post(EXECUTE, json={"arguments": {"max_rows": -1}}).status_code == 422
        uri = BASE + "/resources/schemas://fixture/tables"
        assert "users" in client.get(uri).json()["content"]["tables"]
        assert client.get(uri + "/users").json()["content"]["table"]["name"] == "users"
        assert client.get(uri + "/missing").status_code == 404
        search = client.post(
            BASE + "/tools/search_schema/call", json={"arguments": {"keywords": ["users"]}}
        ).json()
        assert search["result"]["matches"][0]["table"] == "users"
    finally:
        ConnectionFactory.close("fixture")


def test_knowledge_and_unavailable_vector_bindings(client, monkeypatch):
    from app.rag import engine

    monkeypatch.setattr(engine, "_engine", None)
    mcp_registry.register(local_catalog.knowledge_mcp_config)
    mcp_registry.register(local_catalog.vector_mcp_config)
    assert client.post(SERVERS + "/Knowledge MCP Server/health").json()["status"] == "active"
    terms = client.get(BASE + "/resources/glossary://ecommerce/terms").json()["content"]["terms"]
    assert terms
    response = client.post(
        BASE + "/tools/lookup_term/call",
        json={"arguments": {"term": terms[0]["term"], "domain": "ecommerce"}},
    )
    assert response.json()["result"]["matches"][0]["term"] == terms[0]["term"]
    assert client.post(SERVERS + "/Vector MCP Server/health").json()["status"] == "error"
    assert client.post(BASE + "/tools/refresh_index/call", json={}).status_code == 501
    assert client.get(BASE + "/resources/embeddings://schema/").status_code == 503


def test_shared_worker_projects_maintenance_mode(client, monkeypatch):
    mcp_registry.register(local_catalog.db_mcp_config)
    monkeypatch.setattr(settings, "shared_worker_release", "offline")
    assert client.get(SERVERS).json()["configuration_read_only"] is True
    assert client.post(DB + "/stop").status_code == 409


def test_learning_reads_the_local_feedback_database(client, tmp_path, monkeypatch):
    import importlib

    from app.learning.feedback_collector import FeedbackCollector

    feedback = FeedbackCollector(str(tmp_path / "fixture.sqlite"))
    monkeypatch.setattr(
        importlib.import_module("app.learning.feedback_collector"),
        "feedback_collector",
        feedback,
    )
    try:
        mcp_registry.register(local_catalog.learning_mcp_config)
        feedback.collect("s1", "q1", "test", "SELECT 1", rating=4, domain_id="sales")
        feedback.collect("s1", "q2", "test", "SELECT 2", rating=1, domain_id="other")
        health = client.post(SERVERS + "/Learning MCP Server/health").json()
        assert health["status"] == "active" and health["remote_checked"] is False
        rows = client.get(BASE + "/resources/feedback://sales/recent").json()["content"]
        assert rows["count"] == 1 and rows["records"][0]["query_id"] == "q1"
        stats = client.post(
            BASE + "/tools/get_feedback_stats/call", json={"arguments": {"domain": "sales"}},
        ).json()["result"]
        assert stats["total"] == 1 and stats["avg_rating"] == 4
        bad = client.post(BASE + "/tools/list_feedback/call", json={"arguments": {"limit": 101}})
        assert bad.status_code == 422
        assert client.post(BASE + "/tools/approve_rule/call", json={}).status_code == 501
    finally:
        feedback.close()
