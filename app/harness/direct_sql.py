"""Common policy gate for authenticated SQL paths outside a WorkflowRunner."""

from typing import Any

from app.config.settings import settings
from app.harness.permission import PermissionManager
from app.models.schema import SchemaSnapshot
from app.nodes.base import NodeInput, NodeOutput
from app.nodes.execute_sql import ExecuteSQLNode, SQLReadExecutor


class DirectSQLPermissionError(PermissionError):
    """The current execution policy is missing, invalid, or does not grant a read."""


def _limit(configured: int, deployment: int, requested: int | None) -> int:
    values = [configured, deployment]
    if requested is not None:
        values.append(requested)
    if any(type(v) is not int or v < 1 for v in values):
        raise ValueError("Missing or invalid direct execution limit")
    return min(values)


def direct_read_limits(
    *, max_rows: int | None = None, timeout_ms: int | None = None, explain: bool = False,
) -> dict[str, int]:
    """Require explicit tool grants and intersect all execution limits."""
    from app.workflow.query_service import get_query_agent_config

    try:
        policy = get_query_agent_config()
        node = policy.nodes[ExecuteSQLNode.name]
        permissions = PermissionManager(rules=[node.permissions])
        tools = set(ExecuteSQLNode.required_tools).union(node.tools)
        if not all(permissions.is_allowed(tool) for tool in tools):
            raise PermissionError
        if explain:
            inspector = policy.nodes["explain_plan"]
            manager = PermissionManager(rules=[inspector.permissions])
            if not all(manager.is_allowed(t) for t in {"execute_explain", *inspector.tools}):
                raise PermissionError
        limits = policy.constraints
        return {
            "max_rows": _limit(limits.max_result_rows, settings.max_result_rows, max_rows),
            "timeout_ms": _limit(
                limits.statement_timeout_ms, settings.statement_timeout_ms, timeout_ms,
            ),
        }
    except Exception:
        # A missing file, malformed YAML, omitted permission or "ask" must never
        # fall back to a cached grant or expose configuration content to users.
        raise DirectSQLPermissionError("Direct SQL read permission not granted") from None


async def execute_direct_read(
    sql: str,
    *,
    connection: Any,
    db_id: str = "",
    max_rows: int | None = None,
    timeout_ms: int | None = None,
    explain: bool = False,
    schema: SchemaSnapshot | None = None,
) -> NodeOutput:
    """Use the shared bounded read executor after checking the active policy."""
    config = direct_read_limits(
        max_rows=max_rows, timeout_ms=timeout_ms,
        explain=explain or SQLReadExecutor.is_explain(sql),
    )
    if explain:
        sql = SQLReadExecutor._explain_statement(connection, sql)
    return await SQLReadExecutor().execute_read(
        NodeInput(
            query_text=sql,
            context={"sql": sql, "connection": connection, "db_id": db_id, "schema": schema},
            config=config,
        )
    )
