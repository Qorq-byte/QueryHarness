"""SQL utility API endpoints — explain, translate, format, validate."""

from __future__ import annotations

from typing import Any

import sqlglot
import sqlparse
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlglot import exp

from app.security.sql_policy import require_read_query

router = APIRouter()


def _normalize_dialect(dialect: str) -> str:
    normalized = dialect.strip().lower()
    return {"postgresql": "postgres", "ansi": ""}.get(normalized, normalized)


class SQLRequest(BaseModel):
    sql: str = Field(..., min_length=1, max_length=50000)
    dialect: str = Field(default="ansi", max_length=64)
    target_dialect: str = Field(default="", max_length=64)


def _single_statement(body: SQLRequest) -> exp.Expr:
    """Accept one complete statement, ignoring trailing comment-only separators."""
    try:
        parsed = sqlglot.parse(body.sql, read=_normalize_dialect(body.dialect) or None)
    except (sqlglot.errors.SqlglotError, ValueError, RecursionError):
        raise HTTPException(400, "无法解析 SQL，请检查语法和源方言") from None
    statements = [s for s in parsed if s is not None and not isinstance(s, exp.Semicolon)]
    if len(statements) != 1:
        raise HTTPException(400, "请输入一条完整的 SQL 语句")
    tree = statements[0]
    # SQLGlot also parses scalars, bare identifiers and aliases as expressions.
    if not isinstance(
        tree,
        exp.Query | exp.DDL | exp.DML | exp.Drop | exp.Alter | exp.TruncateTable
        | exp.Show | exp.Describe | exp.Set | exp.Use | exp.Values | exp.Pragma
        | exp.Transaction | exp.Commit | exp.Rollback | exp.Grant | exp.Revoke,
    ):
        raise HTTPException(400, "不支持的 SQL 语句或缺少语句关键字")
    if any(not select.expressions for select in tree.find_all(exp.Select)):
        raise HTTPException(400, "SELECT 需要指定查询列或表达式")
    return tree


@router.post("/sql/explain")
async def explain_sql(body: SQLRequest) -> dict[str, Any]:
    """Describe a statement's structure without running a database query."""
    tree = _single_statement(body)
    tables: list[str] = []
    joins: list[dict[str, Any]] = []
    where_conditions: list[str] = []
    order_by_columns: list[str] = []
    has_aggregation = False
    has_subquery = False
    has_cte = False
    for node in tree.walk():
        if isinstance(node, exp.Table):
            tables.append(node.name)
        elif isinstance(node, exp.Join):
            table_name = node.this.name if isinstance(node.this, exp.Table) else str(node.this)
            joins.append({"kind": node.kind or "JOIN", "table": table_name})
        elif isinstance(node, exp.Where):
            where_conditions.append(str(node.this)[:120])
        elif isinstance(node, exp.Order):
            for col in node.expressions:
                order_by_columns.append(str(col)[:60])
        elif isinstance(node, exp.Avg | exp.Sum | exp.Count | exp.Max | exp.Min):
            has_aggregation = True
        elif isinstance(node, exp.Subquery):
            has_subquery = True
        elif isinstance(node, exp.CTE):
            has_cte = True
    warnings: list[str] = []
    if not where_conditions and tables:
        warnings.append("未检测到 WHERE 子句，可能存在全表扫描风险")
    plan_lines: list[str] = []
    if tables:
        plan_lines.append(f"扫描表: {', '.join(tables)}")
    if joins:
        for j in joins:
            plan_lines.append(f"  {j['kind']} {j['table']}")
    if where_conditions:
        plan_lines.append(f"过滤条件: {'; '.join(where_conditions[:3])}")
    if has_aggregation:
        plan_lines.append("聚合操作: 是")
    return {
        "status": "analyzed",
        "dialect": body.dialect or "ansi",
        "tables": tables,
        "join_count": len(joins),
        "joins": joins,
        "where_conditions": where_conditions,
        "order_by": order_by_columns,
        "has_aggregation": has_aggregation,
        "has_subquery": has_subquery,
        "has_cte": has_cte,
        "statement_count": 1,
        "warnings": warnings,
        "plan_text": "\n".join(plan_lines) if plan_lines else "简单查询",
    }


@router.post("/sql/translate")
async def translate_sql(body: SQLRequest) -> dict[str, Any]:
    """Translate one complete statement or return a controlled failure."""
    if not body.target_dialect.strip():
        raise HTTPException(400, "target_dialect is required")
    tree = _single_statement(body)
    try:
        translated = tree.sql(
            dialect=_normalize_dialect(body.target_dialect) or None,
            unsupported_level=sqlglot.ErrorLevel.RAISE,
        )
    except (sqlglot.errors.SqlglotError, ValueError, RecursionError):
        raise HTTPException(400, "SQL 翻译失败，请检查目标方言和语句兼容性") from None
    if not translated.strip():
        raise HTTPException(400, "翻译结果为空")
    return {
        "status": "translated",
        "source_dialect": body.dialect or "ansi",
        "target_dialect": body.target_dialect,
        "source_sql": body.sql,
        "translated_sql": translated,
    }


@router.post("/sql/format")
async def format_sql(body: SQLRequest) -> dict[str, Any]:
    """Format one statement without rewriting strings or comments as keywords."""
    _single_statement(body)
    try:
        formatted = sqlparse.format(body.sql, reindent=True, keyword_case="upper", indent_width=2)
    except (sqlparse.exceptions.SQLParseError, ValueError, RecursionError):
        raise HTTPException(400, "SQL 格式化失败，请检查语法") from None
    return {
        "status": "formatted",
        "dialect": body.dialect or "ansi",
        "source_sql": body.sql,
        "formatted_sql": formatted,
    }


@router.post("/sql/validate")
async def validate_sql(body: SQLRequest) -> dict[str, Any]:
    """Report syntax and read policy separately. This never grants execution."""
    errors: list[str] = []
    syntax_ok = False
    try:
        _single_statement(body)
        syntax_ok = True
        require_read_query(body.sql, dialect=_normalize_dialect(body.dialect))
    except HTTPException as exc:
        errors.append(str(exc.detail))
    except (ValueError, RecursionError):
        errors.append("此语句未通过只读查询策略，无法执行")
    return {
        "status": "valid" if not errors else "invalid",
        "syntax_ok": syntax_ok,
        "read_only": not errors,
        "errors": errors,
        "warnings": [],
        "dialect": body.dialect or "ansi",
    }
