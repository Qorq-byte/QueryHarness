"""DuckDB namespace state; never mutate search_path or rewrite submitted SQL."""

from app.db.execution_types import DuckReadConnection
from app.db.sqlite_source import SchemaSourceChangedError
from app.models.schema import DuckDBSourceState


class DuckDBSourceScopeError(ValueError):
    """A bound request cannot prove its scope in this native environment."""


def source_state(connection: DuckReadConnection) -> DuckDBSourceState:
    # Use catalog definitions and object identities. Row estimates change on DML.
    # ALTER TABLE can keep its OID, but CREATE OR REPLACE VIEW allocates a new one.
    rows = connection.execute("""
        WITH objects AS (
            SELECT database_name, schema_name, temporary, table_name AS object_name,
                   hash('table', table_oid, table_name, sql, comment, index_count) AS revision
            FROM duckdb_tables() WHERE NOT internal
            UNION ALL
            SELECT database_name, schema_name, temporary, view_name,
                   hash('view', view_oid, view_name, comment)
            FROM duckdb_views() WHERE NOT internal
        ), revisions AS (
            SELECT list([schema_name, object_name] ORDER BY schema_name, object_name)
                       FILTER (WHERE temporary) AS temporary_objects,
                   coalesce(bit_xor(revision) FILTER (
                       WHERE NOT temporary AND database_name = current_database()
                         AND schema_name = 'main'
                   ), 0) AS main_revision
            FROM objects
        )
        SELECT d.database_name, d.database_oid, s.schema_name, s.oid,
               current_setting('search_path'), r.temporary_objects, r.main_revision
        FROM duckdb_databases() d
        JOIN duckdb_schemas() s ON s.database_oid = d.database_oid
        CROSS JOIN revisions r
        WHERE d.database_name = current_database() AND s.schema_name = current_schema()
    """).fetchall()
    if len(rows) != 1:
        raise ValueError("Cannot determine DuckDB source namespace")
    row = rows[0]
    return DuckDBSourceState(
        str(row[0]), int(row[1]), str(row[2]), int(row[3]), str(row[4]),
        tuple((str(item[0]), str(item[1])) for item in row[5] or []), int(row[6]),
    )


def require_source_state(connection: DuckReadConnection, expected: DuckDBSourceState) -> None:
    current = source_state(connection)
    if current != expected:
        raise SchemaSourceChangedError("Schema source changed; submit a new query")
    if current.schema_name.casefold() != "main" or current.temporary_objects:
        raise DuckDBSourceScopeError(
            "DuckDB source scope unsupported; use main without user temporary objects"
        )
