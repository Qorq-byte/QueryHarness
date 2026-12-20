"""Schema management API endpoints.

See SPEC §6.2 (Schema management API) for the full specification.

Phase 1 endpoints:
  - GET  /api/v1/databases         — list connected databases
  - POST /api/v1/databases/test    — test a database connection
  - POST /api/v1/databases/connect — add a new database connection
  - GET  /api/v1/schema/{db_id}    — get schema snapshot

Phase 3 endpoints:
  - POST /api/v1/schema/{db_id}/refresh — refresh schema cache (re-extract)
  - GET  /api/v1/schema/{db_id}/search  — search tables and columns
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query

from app.db.connections import ConnectionFactory, DatabaseType
from app.db.runtime import lease
from app.db.schema_extractor import SchemaExtractor
from app.models.schema import SchemaSnapshot

router = APIRouter()


@router.get("/databases")
async def list_databases() -> dict[str, Any]:
    """List all connected databases."""
    connections = ConnectionFactory.list_all()
    return {
        "databases": [
            {
                "db_id": c.db_id,
                "db_type": c.db_type.value,
                "alias": c.alias,
                "host": c.host,
                "database_name": c.database_name,
                "status": c.status,
            }
            for c in connections
        ]
    }


@router.post("/databases/test")
async def test_connection(body: dict[str, Any]) -> dict[str, Any]:
    """Test a database connection without storing it.

    Request body:
        {
            "db_type": "sqlite",
            "config": {"path": ":memory:"}
        }
    """
    db_type_str = body.get("db_type", "")
    config = body.get("config", {})

    try:
        db_type = DatabaseType(db_type_str)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported database type: '{db_type_str}'. "
            f"Available: {[d.value for d in DatabaseType]}",
        ) from None

    catalogs: list[str] = []
    try:
        async with ConnectionFactory.probe(db_type, config) as conn:
            # Quick test: try a simple query on drivers with a query interface.
            if db_type == DatabaseType.SQLITE or db_type == DatabaseType.DUCKDB:
                conn.execute("SELECT 1")
            elif db_type == DatabaseType.POSTGRESQL:
                await conn.fetch("SELECT 1")
            elif db_type == DatabaseType.MYSQL:
                cursor = await conn.cursor()
                try:
                    await cursor.execute("SHOW DATABASES")
                    rows = await cursor.fetchall()
                    catalogs = [r[0] for r in rows]
                finally:
                    await cursor.close()
            elif db_type == DatabaseType.SNOWFLAKE:
                probe_result = await conn.query("SELECT 1", max_rows=1, timeout=10.0)
                if probe_result["rows"] != [[1]]:
                    raise ConnectionError("Snowflake test query returned an unexpected result")
        result: dict[str, Any] = {
            "status": "ok",
            "message": f"Successfully connected to {db_type_str}",
        }
        if catalogs:
            result["catalogs"] = catalogs
        return result
    except NotImplementedError as e:
        raise HTTPException(status_code=501, detail="Unsupported database driver") from e
    except Exception as e:
        raise HTTPException(status_code=400, detail="Connection failed") from e


@router.post("/databases/connect")
async def connect_database(body: dict[str, Any]) -> dict[str, Any]:
    """Add a new database connection (persisted for the session).

    Request body:
        {
            "db_type": "sqlite",
            "config": {"path": "/path/to/db.sqlite"},
            "alias": "my_sqlite_db"
        }
    """
    db_type_str = body.get("db_type", "")
    config = body.get("config", {})
    alias = body.get("alias", db_type_str)

    try:
        db_type = DatabaseType(db_type_str)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported database type: '{db_type_str}'",
        ) from None

    alias_key = re.sub(r"[^a-zA-Z0-9_-]", "_", str(alias))[:48]
    db_id = f"{db_type_str}_{alias_key}_{uuid4().hex}"

    try:
        config_with_alias = {**config, "alias": alias}
        await ConnectionFactory.create(db_type, config_with_alias, db_id=db_id)
        info = ConnectionFactory.get_info(db_id)

        # Trigger background schema RAG indexing
        _schedule_background_schema_indexing(db_id)

        return {
            "status": "connected",
            "db_id": db_id,
            "db_type": info.db_type.value,
            "alias": alias,
            "database_name": info.database_name,
        }
    except NotImplementedError as e:
        raise HTTPException(status_code=501, detail="Unsupported database driver") from e
    except Exception as e:
        raise HTTPException(status_code=400, detail="Connection failed") from e


async def _snapshot(db_id: str) -> SchemaSnapshot:
    """Read metadata through the same cache and source checks as the workflow."""
    try:
        conn = ConnectionFactory.get(db_id)
        info = ConnectionFactory.get_info(db_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Database not found") from None
    try:
        snapshot = await SchemaExtractor.cached_extract(conn, info.db_type, info.database_name)
    except NotImplementedError as exc:
        raise HTTPException(status_code=501, detail="Schema unavailable for this driver") from exc
    except Exception as exc:
        if not ConnectionFactory.is_current(db_id, conn):
            raise HTTPException(status_code=409, detail="Database connection changed") from exc
        raise HTTPException(status_code=500, detail="Schema extraction failed") from exc
    if not ConnectionFactory.is_current(db_id, conn):
        raise HTTPException(status_code=409, detail="Database connection changed")
    return snapshot


@router.get("/schema/{db_id}")
async def get_schema(db_id: str) -> dict[str, Any]:
    """Get the full schema snapshot for a connected database."""
    snapshot = await _snapshot(db_id)

    return {
        "db_id": db_id,
        "database_type": snapshot.database_type,
        "database_name": snapshot.database_name,
        "table_count": len(snapshot.tables),
        "tables": {
            name: {
                "name": t.name,
                "comment": t.comment,
                "column_count": len(t.columns),
                "row_count_estimate": t.row_count_estimate,
                "columns": [
                    {
                        "name": c.name,
                        "type": c.type,
                        "nullable": c.nullable,
                        "is_primary_key": c.is_primary_key,
                        "is_foreign_key": c.is_foreign_key,
                        "references": list(c.references) if c.references else None,
                        "comment": c.comment,
                        "is_pii": c.is_pii,
                        "pii_type": c.pii_type,
                    }
                    for c in t.columns
                ],
                "foreign_keys": [
                    {
                        "name": fk.name,
                        "column": fk.column,
                        "ref_table": fk.ref_table,
                        "ref_column": fk.ref_column,
                    }
                    for fk in t.foreign_keys
                ],
            }
            for name, t in snapshot.tables.items()
        },
    }


# ── Phase 3 endpoints ─────────────────────────────────────────────────


@router.post("/schema/{db_id}/refresh")
async def refresh_schema(db_id: str) -> dict[str, Any]:
    """Refresh the schema cache for a connected database.

    Re-extracts the full schema snapshot from the live database connection.
    This is useful after DDL changes (new tables, altered columns, etc.).
    """
    import contextlib

    from app.db.schema_refresh import (
        SchemaIndexWriter,
        SchemaRefreshConflictError,
        SchemaRefreshNotFoundError,
        refresh_database_schema,
    )
    from app.rag import get_schema_rag
    from app.rag.converters import snapshot_to_schema_docs

    index: SchemaIndexWriter | None = None
    with contextlib.suppress(Exception):
        index = get_schema_rag()
    try:
        result = await refresh_database_schema(
            db_id, index, document_builder=snapshot_to_schema_docs,
        )
    except SchemaRefreshNotFoundError:
        raise HTTPException(status_code=404, detail=f"Database '{db_id}' not found.") from None
    except SchemaRefreshConflictError as exc:
        raise HTTPException(
            status_code=409,
            detail={"code": "SCHEMA_REFRESH_CONFLICT", "message": str(exc)},
        ) from exc
    except NotImplementedError as exc:
        raise HTTPException(status_code=501, detail="Unsupported database driver") from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail="Schema extraction failed") from exc

    snapshot = result.snapshot
    return {
        "status": "refreshed",
        "rag_indexed": result.rag_indexed,
        "warnings": list(result.warnings),
        "db_id": db_id,
        "database_type": snapshot.database_type,
        "database_name": snapshot.database_name,
        "table_count": len(snapshot.tables),
        "tables": sorted(snapshot.tables.keys()),
        "total_columns": sum(len(t.columns) for t in snapshot.tables.values()),
        "refreshed_at": datetime.now().isoformat(),
    }


@router.get("/schema/{db_id}/search")
async def search_schema(
    db_id: str,
    q: str = Query(..., min_length=1, description="Search keyword (table or column name)"),
    search_tables: bool = Query(default=True, description="Include table names in search"),
    search_columns: bool = Query(default=True, description="Include column names in search"),
    search_comments: bool = Query(default=True, description="Include comments in search"),
    limit: int = Query(default=20, ge=1, le=100, description="Max results"),
) -> dict[str, Any]:
    """Search tables and columns in a database schema by keyword.

    Performs case-insensitive substring matching against table names,
    column names, and optionally comments.
    """
    query_lower = q.strip().casefold()
    if not query_lower:
        raise HTTPException(status_code=422, detail="Search keyword required")
    snapshot = await _snapshot(db_id)
    results: list[dict[str, Any]] = []

    for table_name, table in snapshot.tables.items():
        table_match = False

        # Check table name match
        if search_tables and query_lower in table_name.casefold():
            table_match = True

        # Check table comment match
        if search_comments and table.comment and query_lower in table.comment.casefold():
            table_match = True

        # Check column matches
        matched_columns: list[dict[str, Any]] = []
        for col in table.columns:
            col_match = False
            if search_columns and query_lower in col.name.casefold():
                col_match = True
            if search_comments and col.comment and query_lower in col.comment.casefold():
                col_match = True

            if col_match:
                matched_columns.append({
                    "name": col.name,
                    "type": col.type,
                    "nullable": col.nullable,
                    "is_primary_key": col.is_primary_key,
                    "is_foreign_key": col.is_foreign_key,
                    "comment": col.comment,
                })

        if table_match or matched_columns:
            results.append({
                "table_name": table_name,
                "comment": table.comment,
                "column_count": len(table.columns),
                "table_match": table_match,
                "matched_columns": matched_columns,
            })

        if len(results) > limit:
            break

    return {
        "db_id": db_id,
        "query": q,
        "total_matches": min(len(results), limit),
        "truncated": len(results) > limit,
        "results": results[:limit],
    }


# ── Disconnect ───────────────────────────────────────────────────────────


@router.delete("/databases/{db_id}")
async def disconnect_database(db_id: str) -> dict[str, Any]:
    """Remove and close a database connection."""
    try:
        info = ConnectionFactory.get_info(db_id)
    except KeyError:
        raise HTTPException(
            status_code=404,
            detail=f"Database '{db_id}' not found.",
        ) from None

    from app.rag.engine import get_rag_engine

    try:
        engine = get_rag_engine()
    except RuntimeError:
        engine = None
    if engine is not None:
        # Cancellation/failure after closing must not leave stale contents trusted.
        engine.schema_rag.require_refresh({db_id})
    await ConnectionFactory.aclose(db_id)

    rag_index_cleared = False
    if engine is not None:
        from app.db.schema_refresh import clear_database_schema_index

        try:
            await clear_database_schema_index(
                db_id, engine.schema_rag, on_cleared=engine.index_refresher.invalidate_database,
            )
            rag_index_cleared = True
        except Exception:
            pass

    return {
        "status": "disconnected",
        "db_id": db_id,
        "db_type": info.db_type.value,
        "alias": info.alias,
        "rag_index_cleared": rag_index_cleared,
        "warnings": [] if rag_index_cleared else [
            "Database disconnected but Schema index was not cleared; retry per-database index clear"
        ],
    }


# ── Database catalogs ──────────────────────────────────────────────────


@router.get("/databases/{db_id}/catalogs")
async def list_catalogs(db_id: str) -> dict[str, Any]:
    """List available databases/catalogs on a connected server.

    For MySQL: runs ``SHOW DATABASES``.
    For PostgreSQL: queries ``pg_database``.
    For SQLite/DuckDB: returns the connected database as a single entry.
    """
    try:
        conn = ConnectionFactory.get(db_id)
        info = ConnectionFactory.get_info(db_id)
    except KeyError:
        raise HTTPException(
            status_code=404,
            detail=f"Database '{db_id}' not found.",
        ) from None

    async with lease(conn):
        if not ConnectionFactory.is_current(db_id, conn):
            raise HTTPException(status_code=409, detail="Database connection changed")
        try:
            if info.db_type == DatabaseType.MYSQL:
                cursor = await conn.cursor()
                try:
                    await cursor.execute("SHOW DATABASES")
                    catalogs = [row[0] for row in await cursor.fetchall()]
                finally:
                    await cursor.close()
            elif info.db_type == DatabaseType.POSTGRESQL:
                rows = await conn.fetch(
                    "SELECT datname FROM pg_database "
                    "WHERE datistemplate = false ORDER BY datname"
                )
                catalogs = [row["datname"] for row in rows]
            else:
                catalogs = [info.database_name]
        except Exception as exc:
            raise HTTPException(status_code=500, detail="Failed to list catalogs") from exc

    return {
        "db_id": db_id,
        "db_type": info.db_type.value,
        "current_database": info.database_name,
        "catalogs": catalogs,
        "count": len(catalogs),
    }


# ── PII summary (SPEC §9.2) ────────────────────────────────────────────────


@router.get("/schema/{db_id}/pii-summary")
async def get_pii_summary(db_id: str) -> dict[str, Any]:
    """Get a summary of PII (personally identifiable information) columns.

    Returns the count of detected PII columns grouped by ``pii_type``,
    along with per-table details. Useful for security audits and
    verifying that the schema extraction pipeline is correctly flagging
    sensitive columns.
    """
    snapshot = await _snapshot(db_id)

    from app.db.pii_detector import PiiDetector

    summary = PiiDetector().get_pii_summary(snapshot)
    return {
        "db_id": db_id,
        "database_name": snapshot.database_name,
        **summary,
    }


# ── Helpers ────────────────────────────────────────────────────────────────


def _schedule_background_schema_indexing(db_id: str) -> None:
    """Fire-and-forget background task: extract schema and index into RAG.

    Uses asyncio.create_task so the connect endpoint returns immediately
    without waiting for schema extraction + embedding generation.
    """
    try:

        async def _index_schema_background(db_id: str) -> None:
            import contextlib

            with contextlib.suppress(Exception):
                from app.db.schema_refresh import refresh_database_schema
                from app.rag import get_schema_rag
                from app.rag.converters import snapshot_to_schema_docs

                await refresh_database_schema(
                    db_id, get_schema_rag(), document_builder=snapshot_to_schema_docs,
                )

        from app.background import start_background

        start_background(_index_schema_background(db_id))
    except Exception:
        pass
