"""The SQL toolbox cannot report a partial translation or imply write access."""

import pytest

from app.api import create_app
from app.mcp.fastmcp_server import create_nl2sql_server
from tests.api_client import authenticated_client


@pytest.fixture(scope="module")
def client():
    return authenticated_client(create_app())


@pytest.mark.parametrize(
    "sql",
    ["   ", "-- text", "/* comment */ ;", "SELECT", "SELECT 1; SELECT 2", "invalid"],
)
def test_toolbox_rejects_missing_invalid_or_multiple_statements(client, sql):
    body = {"sql": sql, "target_dialect": "postgresql"}
    for route in ("sql/explain", "query/explain", "sql/translate", "sql/format"):
        result = client.post(f"/api/v1/{route}", json=body)
        assert result.status_code == 400, (route, result.text)
    response = client.post("/api/v1/sql/validate", json=body)
    assert response.status_code == 200
    validation = response.json()
    assert validation["status"] == "invalid"
    assert validation["syntax_ok"] is False
    assert validation["read_only"] is False
    assert validation["errors"]


def test_syntax_success_and_read_only_policy_are_separate(client):
    result = client.post("/api/v1/sql/validate", json={"sql": "DELETE FROM items"})
    assert result.status_code == 200
    assert result.json()["syntax_ok"] is True
    assert result.json()["read_only"] is False
    assert result.json()["status"] == "invalid"
    assert result.json()["errors"]


def test_literal_semicolon_comment_and_parentheses_are_single_valid_statement(client):
    sql = "select 'from (; select' as label; -- trailing"
    body = {"sql": sql, "dialect": "postgresql", "target_dialect": "sqlite"}
    validation = client.post("/api/v1/sql/validate", json=body).json()
    assert validation["status"] == "valid"
    assert validation["read_only"] is True
    assert validation["warnings"] == []
    assert client.post("/api/v1/sql/explain", json=body).json()["statement_count"] == 1
    translated = client.post("/api/v1/sql/translate", json=body).json()["translated_sql"]
    formatted = client.post("/api/v1/sql/format", json=body).json()["formatted_sql"]
    assert "'from (; select'" in formatted and "'from (; select'" in translated


@pytest.mark.parametrize("body", [{}, {"sql": ""}, {"sql": 1}, {"sql": "x" * 50001}])
def test_explain_alias_uses_request_schema(client, body):
    for route in ("sql/explain", "query/explain"):
        assert client.post(f"/api/v1/{route}", json=body).status_code == 422


def test_dialect_errors_do_not_include_sql_contents(client):
    body = {"sql": "SELECT 'private note'", "target_dialect": "unknown-dialect"}
    response = client.post("/api/v1/sql/translate", json=body)
    assert response.status_code == 400
    assert "private note" not in response.text


async def test_mcp_translation_rejects_multiple_statements_and_unknown_target():
    server = create_nl2sql_server()
    for sql, target in [("SELECT 1; SELECT 2", "sqlite"), ("SELECT 1", "invalid")]:
        result = await server.call_tool("translate_sql", {"sql": sql, "target_dialect": target})
        assert result.structured_content["error"]
        assert result.structured_content["translated"] is False
