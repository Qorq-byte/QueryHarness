"""Read-only tools use one active permission and resource policy."""

from copy import deepcopy

import pytest

from app.config.settings import settings
from app.harness.config_loader import ConfigLoader
from app.harness.direct_sql import DirectSQLPermissionError, execute_direct_read
from app.workflow import query_service


@pytest.fixture
def policy(monkeypatch):
    config = deepcopy(query_service._CONFIG_LOADER.load())
    monkeypatch.setattr(query_service._CONFIG_LOADER, "load", lambda: config)
    return config


@pytest.mark.parametrize("level", ["deny", "ask", "invalid", None])
async def test_direct_read_requires_permission(policy, in_memory_sqlite, level):
    policy.nodes["execute_sql"].permissions = {} if level is None else {"execute_read_query": level}
    with pytest.raises(DirectSQLPermissionError):
        await execute_direct_read("SELECT 1", connection=in_memory_sqlite)


async def test_unavailable_policy_fails_closed(tmp_path, monkeypatch, in_memory_sqlite):
    path = tmp_path / "unknown.yml"
    monkeypatch.setattr(query_service, "_CONFIG_LOADER", ConfigLoader(str(path)))
    with pytest.raises(DirectSQLPermissionError) as failure:
        await execute_direct_read("SELECT 1", connection=in_memory_sqlite)
    assert str(path) not in str(failure.value)


@pytest.mark.parametrize("caps", [(3, 4, 2), (4, 2, 3), (2, 3, 4)])
async def test_direct_read_limits(policy, monkeypatch, in_memory_sqlite, caps):
    policy.constraints.max_result_rows = caps[0]
    monkeypatch.setattr(settings, "max_result_rows", caps[1])
    output = await execute_direct_read(
        "SELECT 1 UNION ALL SELECT 2 UNION ALL SELECT 3",
        connection=in_memory_sqlite, max_rows=caps[2],
    )
    assert output.result["rows"] == [[1], [2]]
    assert output.result["truncated"] is True


async def test_clarification_cannot_execute_and_explain_remains_read_only(in_memory_sqlite):
    draft = await execute_direct_read(
        "-- CLARIFICATION: Need metric\nSELECT 1", connection=in_memory_sqlite
    )
    assert draft.metadata["status"] == "blocked"
    assert draft.result is None
    plan = await execute_direct_read("EXPLAIN SELECT 1", connection=in_memory_sqlite)
    assert plan.metadata["status"] == "success"
    assert plan.result["row_count"] > 0


async def test_statement_timeout_from_agent_policy_is_observed(policy, in_memory_sqlite):
    policy.constraints.statement_timeout_ms = 1
    result = await execute_direct_read(
        "WITH RECURSIVE n(v) AS (SELECT 1 UNION ALL SELECT v+1 FROM n WHERE v<1000000)"
        " SELECT SUM(v) FROM n",
        connection=in_memory_sqlite, timeout_ms=2000,
    )
    assert result.metadata["status"] == "execution_error"
    follow_up = await execute_direct_read("SELECT 1", connection=in_memory_sqlite)
    assert follow_up.result["row_count"] == 1


@pytest.mark.parametrize(
    ("node", "tool"), [("execute_sql", "execute_read_query"), ("explain_plan", "execute_explain")]
)
async def test_standalone_explain_requires_both_grants(policy, in_memory_sqlite, node, tool):
    from app.nodes.base import NodeInput
    from app.nodes.execute_sql import ExecuteSQLNode
    from app.nodes.explain_plan import ExplainPlanNode

    policy.nodes[node].permissions[tool] = "deny"
    # FastMCP sends a prefixed statement. The workflow can also request a plan
    # via its node config. Both paths must check the same EXPLAIN grant.
    with pytest.raises(DirectSQLPermissionError):
        await execute_direct_read("  explain query plan SELECT 1", connection=in_memory_sqlite)
    for sql, config in [("EXPLAIN SELECT 1", {}), ("SELECT 1", {"explain": True})]:
        blocked = await ExecuteSQLNode().execute(NodeInput(
            query_text=sql, context={"connection": in_memory_sqlite}, config=config,
        ))
        assert blocked.errors and blocked.metadata["status"] == "blocked"
    result = await ExplainPlanNode().execute(NodeInput(
        query_text="SELECT 1", context={"connection": in_memory_sqlite},
        config={"skip_llm": True},
    ))
    assert result.errors and result.metadata["status"] == "blocked"
    assert result.result is None


async def test_standalone_explain_is_read_only_and_row_bounded(policy, in_memory_sqlite):
    from app.nodes.base import NodeInput
    from app.nodes.explain_plan import ExplainPlanNode

    policy.constraints.max_result_rows = 1
    node = ExplainPlanNode()
    context = {"connection": in_memory_sqlite}
    config = {"skip_llm": True, "max_rows": 10}
    output = await node.execute(NodeInput("SELECT 1 UNION ALL SELECT 2", context, config))
    assert output.result.raw_explain["row_count"] == 1
    assert output.result.raw_explain["truncated"]
    bad = await node.execute(NodeInput("CREATE TABLE bad(name TEXT)", context, config))
    assert bad.errors and bad.result is None
    assert in_memory_sqlite.execute(
        "SELECT count(*) FROM sqlite_master WHERE name='bad'"
    ).fetchone()[0] == 0
