"""Direct reads and the collaboration path must honor the workflow boundary."""

from copy import deepcopy

import pytest

from app.agents.base import AgentResult, AgentStatus
from app.agents.collaboration import run_pipeline
from app.agents.tool_executor import ToolExecutionAgent
from app.workflow import query_service
from tests.test_agents.test_collaboration import _build_test_orch


@pytest.fixture
def policy(monkeypatch):
    config = deepcopy(query_service._CONFIG_LOADER.load())
    monkeypatch.setattr(query_service._CONFIG_LOADER, "load", lambda: config)
    return config


@pytest.mark.parametrize("permission", ["deny", "ask", None])
async def test_agent_fails_closed_without_permission(policy, permission, in_memory_sqlite):
    node = policy.nodes["execute_sql"]
    node.permissions = {} if permission is None else {"execute_read_query": permission}
    result = await ToolExecutionAgent().execute_query(
        "SELECT 1", context={"connection": in_memory_sqlite}
    )
    assert result.status == AgentStatus.ERROR
    assert result.data is None


@pytest.mark.parametrize("sql", ["DELETE FROM scope", "SELECT 1; SELECT 2"])
async def test_agent_enforces_read_only(sql, in_memory_sqlite):
    in_memory_sqlite.executescript("CREATE TABLE scope(n); INSERT INTO scope VALUES (1);")
    result = await ToolExecutionAgent().execute_query(sql, context={"connection": in_memory_sqlite})
    assert result.status == AgentStatus.ERROR
    remaining = in_memory_sqlite.execute("SELECT n FROM scope").fetchall()
    assert [tuple(row) for row in remaining] == [(1,)]


async def test_agent_applies_yaml_row_limit(policy, in_memory_sqlite):
    policy.constraints.max_result_rows = 1
    result = await ToolExecutionAgent().execute_query(
        "SELECT 1 UNION ALL SELECT 2", context={"connection": in_memory_sqlite, "max_rows": 2},
    )
    assert result.status == AgentStatus.DONE
    assert result.data["rows"] == [[1]]
    assert result.data["truncated"] is True


@pytest.mark.parametrize("broken", ["sql_validator", "sql_generator"])
async def test_collaboration_does_not_resubmit_previous_sql(broken):
    orch = _build_test_orch()
    context = {"sql": "SELECT 99", "validation_passed": True}

    async def failure(input, context):
        return AgentResult(agent_name=broken, status=AgentStatus.ERROR, errors=["unavailable"])

    orch.get_agent(broken).execute = failure
    results = await run_pipeline(orch, "new question", context)
    assert results[-1].agent_name == "tool_executor"
    assert results[-1].data["skipped"] is True
    assert context["validation_passed"] is False
    if broken == "sql_generator":
        assert not context.get("sql")



async def test_agent_input_can_only_lower_the_context_limit(in_memory_sqlite):
    result = await ToolExecutionAgent().execute(
        {"sql": "SELECT 1 UNION ALL SELECT 2", "max_rows": 2},
        {"connection": in_memory_sqlite, "max_rows": 1},
    )
    assert result.status == AgentStatus.DONE and result.data["rows"] == [[1]]
