"""Offline native metadata, cache provenance, API and connection lifetime regressions."""

import asyncio
import sqlite3
from contextlib import closing

import duckdb
import pytest
from fastapi import HTTPException

from app.api import schema
from app.db.connections import ConnectionFactory, DatabaseType
from app.db.duckdb_source import require_source_state
from app.db.runtime import _GATES_ATTRIBUTE, gate_locked, lease, temporary_gate
from app.db.schema_extractor import SchemaExtractor
from app.db.sqlite_source import SchemaSourceChangedError


async def test_probe_is_not_registered_and_simultaneous_aliases_are_distinct(monkeypatch):
    monkeypatch.setattr(schema, "_schedule_background_schema_indexing", lambda db_id: None)
    prior = await ConnectionFactory.create(DatabaseType.SQLITE, {}, "test_probe")
    prior.execute("CREATE TABLE marker(id INTEGER)")
    body = {"db_type": "sqlite", "alias": "same"}
    identifiers = []
    try:
        result, first, second = await asyncio.gather(
            schema.test_connection(body), schema.connect_database(body),
            schema.connect_database(body),
        )
        identifiers.extend([first["db_id"], second["db_id"]])
        assert result["status"] == "ok"
        assert ConnectionFactory.get("test_probe") is prior
        assert prior.execute("SELECT COUNT(*) FROM marker").fetchone()[0] == 0
        assert first["db_id"] != second["db_id"]
        assert ConnectionFactory.get(first["db_id"]) is not ConnectionFactory.get(second["db_id"])
    finally:
        for identity in ["test_probe", *identifiers]:
            await ConnectionFactory.aclose(identity)


async def test_catalog_rechecks_identity_after_waiting_for_a_reconnect():
    identity = "catalog-replace"
    previous = await ConnectionFactory.create(DatabaseType.SQLITE, {}, identity)
    try:
        async with lease(previous):
            replacing = asyncio.create_task(ConnectionFactory.create(
                DatabaseType.SQLITE, {}, identity,
            ))
            await asyncio.sleep(0)
            catalog = asyncio.create_task(schema.list_catalogs(identity))
            await asyncio.sleep(0)
            assert not replacing.done() and not catalog.done()
        current = await replacing
        with pytest.raises(HTTPException) as failure:
            await catalog
        assert failure.value.status_code == 409
        assert ConnectionFactory.get(identity) is current
    finally:
        await ConnectionFactory.aclose(identity)


async def test_catalog_wait_cancellation_releases_the_lease():
    identity = "catalog-cancel"
    conn = await ConnectionFactory.create(DatabaseType.SQLITE, {}, identity)
    try:
        async with lease(conn):
            pending = asyncio.create_task(schema.list_catalogs(identity))
            await asyncio.sleep(0)
            assert not pending.done()
            pending.cancel()
            with pytest.raises(asyncio.CancelledError):
                await pending
        assert (await schema.list_catalogs(identity))["count"] == 1
    finally:
        await ConnectionFactory.aclose(identity)


async def test_shared_snapshot_and_search_exact_limit():
    identity = "search-metadata"
    conn = await ConnectionFactory.create(DatabaseType.SQLITE, {}, identity)
    try:
        conn.execute("CREATE TABLE one(id INTEGER PRIMARY KEY, user_email TEXT)")
        assert (await schema.get_schema(identity))["table_count"] == 1
        cached = SchemaExtractor._cache[id(conn)]
        await schema.get_pii_summary(identity)
        assert (await schema.search_schema(identity, " ONE ", limit=1))["truncated"] is False
        assert SchemaExtractor._cache[id(conn)] is cached
        conn.execute("CREATE TABLE one_more(id INTEGER)")
        result = await schema.search_schema(identity, "ONE", limit=1)
        assert result["truncated"] is True and len(result["results"]) == 1
        assert result["total_matches"] == 1 and SchemaExtractor._cache[id(conn)] is not cached
        with pytest.raises(HTTPException) as exc:
            await schema.search_schema(identity, "    ", limit=1)
        assert exc.value.status_code == 422
    finally:
        await ConnectionFactory.aclose(identity)


async def test_connection_churn_drops_idle_gates_and_keeps_waiters():
    loop = asyncio.get_running_loop()
    initial = set(getattr(loop, _GATES_ATTRIBUTE, {}))
    for i in range(100):
        identity = f"churn-{i}"
        conn = await ConnectionFactory.create(DatabaseType.SQLITE, {}, identity)
        await SchemaExtractor.cached_extract(conn, DatabaseType.SQLITE)
        await ConnectionFactory.aclose(identity)
    assert set(getattr(loop, _GATES_ATTRIBUTE, {})) == initial
    key = ("contended", id(loop))
    visited = []

    async def critical(value):
        async with temporary_gate(key):
            assert gate_locked(key)
            visited.append(value)
            await asyncio.sleep(0)
            assert visited[-1] == value

    await asyncio.gather(*(critical(i) for i in range(10)))
    assert visited == list(range(10))
    assert not gate_locked(key)
    assert set(getattr(loop, _GATES_ATTRIBUTE, {})) == initial


def test_sqlite_generated_columns_view_and_implicit_composite_fk():
    with closing(sqlite3.connect(":memory:")) as conn:
        conn.executescript("""
            CREATE TABLE sqliteX(id INTEGER PRIMARY KEY AUTOINCREMENT, amount REAL,
                                gross REAL AS (amount * 1.2) STORED,
                                net REAL AS (amount / 1.2) VIRTUAL);
            CREATE TABLE "odd""name"(x INT, y TEXT, PRIMARY KEY(y, x));
            CREATE TABLE child(s TEXT, n INT, FOREIGN KEY(s, n) REFERENCES "odd""name");
            CREATE VIEW totals AS SELECT gross FROM sqliteX;
        """)
        snap = SchemaExtractor._extract_sqlite(conn, "fixture")
        assert "sqlite_sequence" not in snap.tables
        assert snap.tables["sqliteX"].column_names == ["id", "amount", "gross", "net"]
        assert snap.tables["totals"].column_names == ["gross"]
        assert snap.tables["child"].get_column("s").references == ('odd"name', "y")
        assert snap.tables["child"].get_column("n").references == ('odd"name', "x")


async def test_duckdb_ddl_rejects_stale_evidence_without_invalidating_for_dml(monkeypatch):
    monkeypatch.setattr(SchemaExtractor, "_cache", {})
    with closing(duckdb.connect(":memory:")) as conn:
        conn.execute("CREATE TABLE parent(x INT, y INT, PRIMARY KEY(y, x))")
        conn.execute("CREATE TABLE child(s INT, n INT, FOREIGN KEY(s,n) REFERENCES parent(y,x))")
        conn.execute("CREATE VIEW totals AS SELECT s FROM child")
        before = await SchemaExtractor.cached_extract(conn, DatabaseType.DUCKDB)
        assert before.tables["parent"].primary_keys == ["x", "y"]
        assert before.tables["child"].get_column("s").references == ("parent", "y")
        assert before.tables["child"].get_column("n").references == ("parent", "x")
        assert before.tables["totals"].column_names == ["s"]
        conn.execute("INSERT INTO parent VALUES (1,2)")
        assert (await SchemaExtractor.cached_extract(conn, DatabaseType.DUCKDB)).from_cache
        conn.execute("ALTER TABLE child ADD COLUMN amount INT")
        with pytest.raises(SchemaSourceChangedError):
            require_source_state(conn, before.duckdb_source_state)
        changed = await SchemaExtractor.cached_extract(conn, DatabaseType.DUCKDB)
        assert not changed.from_cache and "amount" in changed.tables["child"].column_names
        conn.execute("CREATE OR REPLACE VIEW totals AS SELECT amount FROM child")
        current = await SchemaExtractor.cached_extract(conn, DatabaseType.DUCKDB)
        assert not current.from_cache and current.tables["totals"].column_names == ["amount"]


def test_duckdb_view_replacement_with_the_same_column_names_changes_the_revision():
    with closing(duckdb.connect(":memory:")) as conn:
        conn.execute("CREATE VIEW totals AS SELECT 1 AS id")
        before = SchemaExtractor._extract_duckdb(conn, "test")
        conn.execute("CREATE OR REPLACE VIEW totals AS SELECT 2 AS id")
        with pytest.raises(SchemaSourceChangedError):
            require_source_state(conn, before.duckdb_source_state)
