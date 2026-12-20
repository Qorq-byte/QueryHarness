"""Multi-dialect schema extractor.

Extracts TableSchema and SchemaSnapshot from live databases.
Implemented: PostgreSQL (public), SQLite (main), DuckDB (current catalog/main),
MySQL, Snowflake, ClickHouse, StarRocks (selected database) and Trino (selected catalog and schema).
Other database types raise NotImplementedError.
"""

import time
from typing import Any

from app.db.connections import DatabaseType
from app.models.schema import (
    ColumnSchema,
    ForeignKey,
    IndexInfo,
    SchemaSnapshot,
    TableSchema,
)


def _quote_identifier(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _add_foreign_key(
    table: TableSchema, name: str, column: str, target: str, reference: str,
) -> None:
    """Record ordered FK pairs, retaining the first target in the column summary."""
    field = table.get_column(column)
    if field is None:
        return
    field.is_foreign_key = True
    if not field.references:
        field.references = (target, reference)
    table.foreign_keys.append(ForeignKey(name, field.name, target, reference))


class SchemaExtractor:
    """Extracts database schema via dialect-specific introspection."""

    _cache: dict[int, tuple[Any, float, SchemaSnapshot]] = {}

    @classmethod
    def invalidate(cls, connection: Any) -> None:
        cls._cache.pop(id(connection), None)

    @classmethod
    async def cached_extract(
        cls, connection: Any, db_type: DatabaseType, db_name: str = ""
    ) -> SchemaSnapshot:
        from app.config.settings import settings
        from app.db.duckdb_source import source_state
        from app.db.runtime import lease, native_call
        from app.db.sqlite_source import schema_version

        # Cache population and execution share the connection gate.
        async with lease(connection):
            source_version = (
                await native_call(connection, lambda: schema_version(connection))
                if db_type == DatabaseType.SQLITE else None
            )
            duckdb_state = (
                await native_call(connection, lambda: source_state(connection))
                if db_type == DatabaseType.DUCKDB else None
            )
            cached = cls._cache.get(id(connection))
            if (
                cached
                and cached[0] is connection
                and cached[2].source_schema_version == source_version
                and cached[2].duckdb_source_state == duckdb_state
                and time.monotonic() - cached[1] < settings.schema_cache_seconds
            ):
                snapshot = cached[2].clone()
                snapshot.from_cache = True
                return snapshot
            snapshot = await cls._extract_unlocked(connection, db_type, db_name)
            cls._cache[id(connection)] = (connection, time.monotonic(), snapshot)
            return snapshot.clone()

    @staticmethod
    async def extract(connection: Any, db_type: DatabaseType, db_name: str = "") -> SchemaSnapshot:
        from app.db.runtime import lease

        async with lease(connection):
            return await SchemaExtractor._extract_unlocked(connection, db_type, db_name)

    @staticmethod
    async def _extract_unlocked(
        connection: Any, db_type: DatabaseType, db_name: str = ""
    ) -> SchemaSnapshot:
        """Extract full schema snapshot from a connected database.

        Args:
            connection: Native database connection (asyncpg, sqlite3, duckdb, etc.).
            db_type: Database type enum.
            db_name: Human-readable database name (defaults to db_type value).

        Returns:
            SchemaSnapshot with all tables and columns. PII columns are
            auto-flagged via :class:`~app.db.pii_detector.PiiDetector`
            (SPEC §9.2) so downstream prompt builders can mask them.
        """
        from app.db.runtime import native_call

        match db_type:
            case DatabaseType.POSTGRESQL:
                snapshot = await SchemaExtractor._extract_postgresql(connection, db_name)
            case DatabaseType.SQLITE:
                snapshot = await native_call(
                    connection, lambda: SchemaExtractor._extract_sqlite(connection, db_name)
                )
            case DatabaseType.DUCKDB:
                snapshot = await native_call(
                    connection, lambda: SchemaExtractor._extract_duckdb(connection, db_name)
                )
            case DatabaseType.MYSQL:
                snapshot = await SchemaExtractor._extract_mysql(connection, db_name)
            case DatabaseType.CLICKHOUSE:
                from app.db.clickhouse_source import ClickHouseConnection

                if not isinstance(connection, ClickHouseConnection):
                    raise ValueError("Invalid ClickHouse connection")
                snapshot = await connection.extract_schema()
            case DatabaseType.TRINO:
                from app.db.trino_source import TrinoConnection

                if not isinstance(connection, TrinoConnection):
                    raise ValueError("Invalid Trino connection")
                snapshot = await connection.extract_schema()
            case DatabaseType.STARROCKS:
                from app.db.starrocks_source import StarRocksConnection

                if not isinstance(connection, StarRocksConnection):
                    raise ValueError("Invalid StarRocks connection")
                snapshot = await connection.extract_schema()
            case DatabaseType.SNOWFLAKE:
                from app.db.snowflake_source import SnowflakeConnection

                if not isinstance(connection, SnowflakeConnection):
                    raise ValueError("Invalid Snowflake connection")
                snapshot = await connection.extract_schema()
            case _:
                raise NotImplementedError(
                    f"Schema extraction for '{db_type}' is not yet implemented (Phase 2+)"
                )

        # Post-processing: auto-detect and flag PII columns (SPEC §9.2).
        # This is non-destructive — only sets ``is_pii`` / ``pii_type`` flags.
        try:
            from app.db.pii_detector import PiiDetector

            PiiDetector().annotate_snapshot(snapshot)
        except Exception:
            # PII detection must never break schema extraction
            pass

        return snapshot

    @staticmethod
    async def _extract_postgresql(conn: Any, db_name: str) -> SchemaSnapshot:
        """Fetch visible public metadata in four queries regardless of the table count."""
        rows = await conn.fetch("""
            SELECT t.table_name, obj_description(c.oid, 'pg_class') AS comment,
                   greatest(c.reltuples::bigint, 0) AS row_estimate
            FROM information_schema.tables t
            JOIN pg_namespace n ON n.nspname = t.table_schema
            JOIN pg_class c ON c.relnamespace = n.oid AND c.relname = t.table_name
            WHERE t.table_schema = 'public'
            ORDER BY t.table_name
        """)
        tables = {
            row["table_name"]: TableSchema(
                name=row["table_name"], schema_name="public",
                comment=row["comment"], row_count_estimate=row["row_estimate"],
            )
            for row in rows
        }

        columns = await conn.fetch("""
            SELECT a.table_name, a.column_name, a.data_type, a.is_nullable, a.column_default,
                   col_description(c.oid, a.ordinal_position) AS comment
            FROM information_schema.columns a
            JOIN pg_namespace n ON n.nspname = a.table_schema
            JOIN pg_class c ON c.relnamespace = n.oid AND c.relname = a.table_name
            WHERE a.table_schema = 'public'
            ORDER BY a.table_name, a.ordinal_position
        """)
        for col in columns:
            tables[col["table_name"]].columns.append(ColumnSchema(
                name=col["column_name"], type=col["data_type"],
                nullable=col["is_nullable"] == "YES", default=col["column_default"],
                comment=col["comment"],
            ))

        keys = await conn.fetch("""
            SELECT rel.relname AS table_name, con.conname AS constraint_name,
                   con.contype = 'p' AS is_primary, a.attname AS column_name,
                   ref.relname AS ref_table, ra.attname AS ref_column
            FROM pg_constraint con
            JOIN pg_class rel ON rel.oid = con.conrelid
            JOIN pg_namespace ns ON ns.oid = rel.relnamespace
            JOIN LATERAL generate_subscripts(con.conkey, 1) AS k(pos) ON true
            JOIN pg_attribute a ON a.attrelid = rel.oid AND a.attnum = con.conkey[k.pos]
            LEFT JOIN pg_class ref ON ref.oid = con.confrelid AND ref.relnamespace = ns.oid
            LEFT JOIN pg_attribute ra ON ra.attrelid = ref.oid AND ra.attnum = con.confkey[k.pos]
            WHERE ns.nspname = 'public' AND con.contype IN ('p', 'f')
            ORDER BY rel.relname, con.conname, k.pos
        """)
        for key in keys:
            table = tables.get(key["table_name"])
            if table is None:
                continue
            if key["is_primary"]:
                if column := table.get_column(key["column_name"]):
                    column.is_primary_key = True
            elif key["ref_table"] in tables:
                _add_foreign_key(
                    table, key["constraint_name"], key["column_name"],
                    key["ref_table"], key["ref_column"],
                )

        indexes = await conn.fetch("""
            SELECT t.relname AS table_name, i.relname AS index_name, ix.indisunique AS is_unique,
                   array_agg(pg_get_indexdef(ix.indexrelid, k.ord, true)
                             ORDER BY k.ord) AS columns
            FROM pg_index ix
            JOIN pg_class i ON i.oid = ix.indexrelid
            JOIN pg_class t ON t.oid = ix.indrelid
            JOIN pg_namespace n ON n.oid = t.relnamespace
            CROSS JOIN LATERAL generate_series(1, ix.indnkeyatts) AS k(ord)
            WHERE n.nspname = 'public'
            GROUP BY t.relname, i.relname, ix.indisunique
            ORDER BY t.relname, i.relname
        """)
        for row in indexes:
            if row["table_name"] in tables:
                tables[row["table_name"]].indexes.append(IndexInfo(
                    name=row["index_name"], columns=list(row["columns"] or []),
                    is_unique=row["is_unique"],
                ))

        return SchemaSnapshot("postgresql", db_name or "postgresql", tables)

    @staticmethod
    def _extract_sqlite(conn: Any, db_name: str) -> SchemaSnapshot:
        """Include generated columns, but omit hidden virtual-table internals."""
        from contextlib import closing

        from app.db.sqlite_source import require_schema_version, schema_version

        source_version = schema_version(conn)
        tables: dict[str, TableSchema] = {}
        primary_keys: dict[tuple[str, int], str] = {}
        with closing(conn.cursor()) as cursor:
            sources = cursor.execute("""
                SELECT name, type FROM main.sqlite_master
                WHERE type IN ('table', 'view') AND lower(name) NOT GLOB 'sqlite_*'
                ORDER BY name
            """).fetchall()
            actual_names = {name.casefold(): name for name, _ in sources}
            for name, kind in sources:
                table = TableSchema(name=name, schema_name="main")
                tables[name] = table
                if kind == "table":
                    cursor.execute(f"SELECT COUNT(*) FROM main.{_quote_identifier(name)}")
                    table.row_count_estimate = cursor.fetchone()[0]

            # Pass the schema explicitly. A same-named temp or attached table must never win.
            for name, col, dtype, required, default, pk in cursor.execute("""
                SELECT t.name, c.name, c.type, c."notnull", c.dflt_value, c.pk
                FROM main.sqlite_master t JOIN pragma_table_xinfo(t.name, 'main') c
                WHERE t.type IN ('table', 'view') AND lower(t.name) NOT GLOB 'sqlite_*'
                  AND c.hidden != 1
                ORDER BY t.name, c.cid
            """):
                tables[name].columns.append(ColumnSchema(
                    name=col, type=dtype or "TEXT", nullable=not required,
                    default=default, is_primary_key=bool(pk),
                ))
                if pk:
                    primary_keys[name, pk - 1] = col

            for name, index, unique, col in cursor.execute("""
                SELECT t.name, i.name, i."unique", c.name
                FROM main.sqlite_master t JOIN pragma_index_list(t.name, 'main') i
                JOIN pragma_index_info(i.name, 'main') c
                WHERE t.type = 'table' AND lower(t.name) NOT GLOB 'sqlite_*'
                ORDER BY t.name, i.seq, c.seqno
            """):
                indexes = tables[name].indexes
                if not indexes or indexes[-1].name != index:
                    indexes.append(IndexInfo(index, [], is_unique=bool(unique)))
                if col is not None:
                    indexes[-1].columns.append(col)

            for name, key, seq, parent, col, ref in cursor.execute("""
                SELECT t.name, k.id, k.seq, k."table", k."from", k."to"
                FROM main.sqlite_master t JOIN pragma_foreign_key_list(t.name, 'main') k
                WHERE t.type = 'table' AND lower(t.name) NOT GLOB 'sqlite_*'
                ORDER BY t.name, k.id, k.seq
            """):
                target = actual_names.get(parent.casefold())
                if target is None:
                    continue
                if ref is None:
                    ref = primary_keys.get((target, seq))
                if ref is not None:
                    _add_foreign_key(tables[name], f"fk_{key}", col, target, ref)
        require_schema_version(conn, source_version)
        return SchemaSnapshot(
            "sqlite", db_name or "sqlite", tables, source_schema_version=source_version,
        )

    @staticmethod
    def _extract_duckdb(conn: Any, db_name: str) -> SchemaSnapshot:
        """Read catalog metadata in batches without executing views or counting user rows."""
        from app.db.duckdb_source import source_state
        from app.db.sqlite_source import SchemaSourceChangedError

        state = source_state(conn)
        catalog = state.catalog_name
        sources = conn.execute("""
            SELECT table_name, comment, estimated_size FROM duckdb_tables()
            WHERE database_name = ? AND schema_name = 'main' AND NOT internal AND NOT temporary
            UNION ALL
            SELECT view_name, comment, 0 FROM duckdb_views()
            WHERE database_name = ? AND schema_name = 'main' AND NOT internal AND NOT temporary
            ORDER BY 1
        """, [catalog, catalog]).fetchall()
        tables = {
            name: TableSchema(
                name=name, schema_name="main", catalog_name=catalog, comment=comment,
                row_count_estimate=int(size or 0),
            )
            for name, comment, size in sources
        }

        columns = conn.execute("""
            SELECT table_name, column_name, data_type, is_nullable, column_default, comment
            FROM duckdb_columns()
            WHERE database_name = ? AND schema_name = 'main' AND NOT internal
            ORDER BY table_name, column_index
        """, [catalog]).fetchall()
        for table, name, kind, nullable, default, comment in columns:
            tables[table].columns.append(ColumnSchema(
                name=name, type=kind or "VARCHAR", nullable=nullable, default=default,
                comment=comment,
            ))

        constraints = conn.execute("""
            SELECT table_name, constraint_name, constraint_type, constraint_column_names,
                   referenced_table, referenced_column_names
            FROM duckdb_constraints()
            WHERE database_name = ? AND schema_name = 'main'
              AND constraint_type IN ('PRIMARY KEY', 'FOREIGN KEY')
            ORDER BY table_name, constraint_index
        """, [catalog]).fetchall()
        for table, name, kind, keys, target, refs in constraints:
            if kind == "PRIMARY KEY":
                for col in tables[table].columns:
                    col.is_primary_key = col.name in keys
            elif target in tables:
                for col_name, ref in zip(keys, refs, strict=True):
                    _add_foreign_key(tables[table], name, col_name, target, ref)

        if source_state(conn) != state:
            raise SchemaSourceChangedError("Schema source changed during introspection")
        return SchemaSnapshot("duckdb", db_name or "duckdb", tables, duckdb_source_state=state)

    @staticmethod
    async def _extract_mysql(conn: Any, db_name: str) -> SchemaSnapshot:
        """Use the current database for every query, including foreign-key targets."""
        cursor = await conn.cursor()
        try:
            await cursor.execute("SELECT DATABASE()")
            row = await cursor.fetchone()
            if not row or not row[0]:
                raise ValueError("Select a database before extracting metadata")
            schema_name = row[0]

            await cursor.execute("""
                SELECT TABLE_NAME, TABLE_COMMENT, TABLE_ROWS FROM information_schema.tables
                WHERE TABLE_SCHEMA = %s AND TABLE_TYPE IN ('BASE TABLE', 'VIEW')
                ORDER BY TABLE_NAME
            """, (schema_name,))
            tables = {
                name: TableSchema(
                    name=name, schema_name=schema_name, comment=comment or None,
                    row_count_estimate=int(estimate or 0),
                )
                for name, comment, estimate in await cursor.fetchall()
            }

            await cursor.execute("""
                SELECT TABLE_NAME, COLUMN_NAME, COLUMN_TYPE, IS_NULLABLE, COLUMN_DEFAULT,
                       COLUMN_COMMENT, COLUMN_KEY
                FROM information_schema.columns
                WHERE TABLE_SCHEMA = %s ORDER BY TABLE_NAME, ORDINAL_POSITION
            """, (schema_name,))
            for table, name, kind, nullable, default, comment, key in await cursor.fetchall():
                tables[table].columns.append(ColumnSchema(
                    name=name, type=kind, nullable=nullable == "YES", default=default,
                    comment=comment or None, is_primary_key=key == "PRI",
                ))

            await cursor.execute("""
                SELECT TABLE_NAME, CONSTRAINT_NAME, COLUMN_NAME,
                       REFERENCED_TABLE_NAME, REFERENCED_COLUMN_NAME
                FROM information_schema.key_column_usage
                WHERE TABLE_SCHEMA = %s AND REFERENCED_TABLE_SCHEMA = %s
                ORDER BY TABLE_NAME, CONSTRAINT_NAME, ORDINAL_POSITION
            """, (schema_name, schema_name))
            for table, key, col, target, ref in await cursor.fetchall():
                if target in tables:
                    _add_foreign_key(tables[table], key, col, target, ref)

            await cursor.execute("""
                SELECT TABLE_NAME, INDEX_NAME, COLUMN_NAME, NON_UNIQUE
                FROM information_schema.statistics
                WHERE TABLE_SCHEMA = %s ORDER BY TABLE_NAME, INDEX_NAME, SEQ_IN_INDEX
            """, (schema_name,))
            for table, name, column, non_unique in await cursor.fetchall():
                indexes = tables[table].indexes
                if not indexes or indexes[-1].name != name:
                    indexes.append(IndexInfo(name=name, columns=[], is_unique=not non_unique))
                if column:
                    indexes[-1].columns.append(column)
        finally:
            await cursor.close()

        return SchemaSnapshot("mysql", schema_name, tables)
