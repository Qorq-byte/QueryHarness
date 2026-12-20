"""Explicit local bindings for the operator catalog. Never dial a registered host."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Annotated, Any, Literal

from fastapi import HTTPException
from pydantic import Field, validate_call

from app.db.connections import ConnectionFactory
from app.mcp.servers.db_server import db_mcp_config
from app.mcp.servers.knowledge_server import knowledge_mcp_config
from app.mcp.servers.learning_server import (
    handle_get_feedback_stats,
    handle_list_feedback,
    learning_mcp_config,
)
from app.mcp.servers.vector_server import vector_mcp_config
from app.models.mcp import MCPServerConfig

BUILTINS = (db_mcp_config, knowledge_mcp_config, vector_mcp_config, learning_mcp_config)
type Handler = Callable[..., Awaitable[dict[str, Any]]]
Text = Annotated[str, Field(min_length=1, max_length=256)]


def builtin(server: MCPServerConfig) -> bool:
    # A registration that happens to share a name or server type has no local authority.
    return any(server is item for item in BUILTINS)


async def check_dependencies(server: MCPServerConfig) -> tuple[bool, str]:
    """Check only local state. No remote endpoint or model is contacted."""
    if server is db_mcp_config:
        if not ConnectionFactory.list_all():
            return False, "本地尚未连接数据库。"
        return True, "已登记本地数据库连接，未向数据库发送探测语句。"
    if server is knowledge_mcp_config:
        from app.api.domains import list_domains

        if not (await list_domains())["total"]:
            return False, "本地领域目录为空。"
        return True, "本地领域目录可读取。"
    if server is vector_mcp_config:
        from app.rag.engine import get_rag_engine

        try:
            get_rag_engine()
        except RuntimeError:
            return False, "本地 RAG 引擎尚未初始化。"
        return True, "本地 RAG 引擎已初始化，未测试嵌入服务。"
    if server is learning_mcp_config:
        await handle_list_feedback(limit=1)
        return True, "本地学习反馈库可读取。"
    return False, "仅登记了外部服务信息，未绑定本地能力或探测远程服务。"


async def _execute(sql: str, db_id: str = "", max_rows: int = 100) -> dict[str, Any]:
    from app.api.query import ExecuteRequest, execute_sql_direct

    return await execute_sql_direct(ExecuteRequest(sql=sql, database=db_id, max_rows=max_rows))


async def _schema(db_id: str) -> dict[str, Any]:
    from app.api.schema import get_schema

    if not db_id.strip():
        targets = ConnectionFactory.list_all()
        if not targets:
            raise HTTPException(503, "尚未连接数据库")
        db_id = targets[0].db_id
    return await get_schema(db_id)


async def _tables(db_id: str = "") -> dict[str, Any]:
    schema = await _schema(db_id)
    tables = list(schema["tables"])
    return {"db_id": schema["db_id"], "tables": tables, "total": len(tables)}


async def _table(table_name: Text, db_id: str = "") -> dict[str, Any]:
    schema = await _schema(db_id)
    if table_name not in schema["tables"]:
        raise HTTPException(404, "未找到指定数据表")
    return {"db_id": schema["db_id"], "table": schema["tables"][table_name]}


async def _table_resource(db_id: str, table: Text) -> dict[str, Any]:
    return await _table(table, db_id)


async def _search(
    keywords: Annotated[list[Text], Field(min_length=1, max_length=20)],
    db_id: str = "",
    mode: Literal["keyword"] = "keyword",
) -> dict[str, Any]:
    schema = await _schema(db_id)
    words = {word.strip().casefold() for word in keywords if word.strip()}
    if not words:
        raise HTTPException(422, "请输入搜索关键词")
    matches = []
    for name, table in schema["tables"].items():
        columns = [
            col["name"] for col in table["columns"]
            if any(word in col["name"].casefold() for word in words)
        ]
        if columns or any(word in name.casefold() for word in words):
            matches.append({"table": name, "columns": columns})
    return {"db_id": schema["db_id"], "mode": mode, "matches": matches, "total": len(matches)}


async def _terms(domain: Text) -> dict[str, Any]:
    from app.api.domains import list_glossary

    return await list_glossary(domain)


async def _rules(domain: Text) -> dict[str, Any]:
    from app.api.domains import list_rules

    return await list_rules(domain)


async def _lookup(term: Text, domain: str = "") -> dict[str, Any]:
    from app.api.domains import list_domains

    domains = [domain] if domain else [item["name"] for item in (await list_domains())["domains"]]
    matches = [
        {"domain": name, **entry}
        for name in domains
        for entry in (await _terms(name))["terms"]
        if term.casefold() in {entry["term"].casefold(), (entry.get("term_en") or "").casefold()}
    ]
    return {"matches": matches, "total": len(matches)}


async def _feedback(
    domain: str = "",
    min_rating: Annotated[int, Field(ge=0, le=5)] = 0,
    limit: Annotated[int, Field(ge=1, le=100)] = 50,
) -> dict[str, Any]:
    return await handle_list_feedback(domain=domain, min_rating=min_rating, limit=limit)


async def _stats(store: Literal["schema", "metrics", "documents"]) -> dict[str, Any]:
    from app.rag.engine import get_rag_engine

    engine = get_rag_engine()
    stores = {
        "schema": engine.schema_rag.stats,
        "metrics": engine.metric_rag.stats,
        "documents": engine.document_store.stats,
    }
    return {"store": store, "stats": stores[store]()}


# Deliberately exclude unbound tools and any action that can rebuild an index,
# invoke an external embedding provider, or mutate a catalog.
_TOOLS: dict[str, Handler] = {
    "execute_read_query": _execute,
    "list_tables": _tables,
    "describe_table": _table,
    "search_schema": _search,
    "lookup_term": _lookup,
    "list_feedback": _feedback,
    "get_feedback_stats": handle_get_feedback_stats,
}
_RESOURCES: dict[str, Handler] = {
    "schemas://{db_id}/tables": _tables,
    "schemas://{db_id}/tables/{table}": _table_resource,
    "glossary://{domain}/terms": _terms,
    "rules://{domain}/": _rules,
    "feedback://{domain}/recent": _feedback,
    "feedback://{domain}/stats": handle_get_feedback_stats,
    "embeddings://{store}/": _stats,
}
_validate = validate_call(config={"strict": True})
TOOLS = {name: _validate(fn) for name, fn in _TOOLS.items()}
RESOURCES = {uri: _validate(fn) for uri, fn in _RESOURCES.items()}
