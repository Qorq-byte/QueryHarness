"""Storage and application startup expose only ready, owned handles."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from fastapi import FastAPI

from app.api import _single_lifespan
from app.storage import mysql_store
from app.storage.mysql_store import MySQLStore, get_store, init_db


@pytest.fixture
def resources(monkeypatch):
    monkeypatch.setattr(MySQLStore, "_instance", None)
    pool = SimpleNamespace(close=Mock(), wait_closed=AsyncMock())
    cursor = AsyncMock()
    connection = SimpleNamespace(close=Mock(), cursor=Mock(return_value=cursor))
    monkeypatch.setattr(mysql_store.aiomysql, "connect", AsyncMock(return_value=connection))
    monkeypatch.setattr(mysql_store.aiomysql, "create_pool", AsyncMock(return_value=pool))
    monkeypatch.setattr(MySQLStore, "init_tables", AsyncMock())
    monkeypatch.setattr(MySQLStore, "seed_defaults", AsyncMock())
    return connection, pool


@pytest.mark.parametrize("stage", ["init_tables", "seed_defaults"])
@pytest.mark.parametrize("failure", [RuntimeError, asyncio.CancelledError])
async def test_unready_pool_is_private_and_discarded_on_failure(resources, stage, failure):
    connection, pool = resources

    async def fail():
        assert get_store() is None
        raise failure

    getattr(MySQLStore, stage).side_effect = fail
    with pytest.raises(failure):
        await init_db()
    assert get_store() is None
    connection.close.assert_called_once()
    pool.close.assert_called_once()
    pool.wait_closed.assert_awaited_once()
    getattr(MySQLStore, stage).side_effect = None
    following = await init_db()
    assert get_store() is following
    await following.close()
    assert get_store() is None


async def test_database_creation_uses_short_lived_connection_even_if_create_denied(resources):
    connection, _ = resources
    execute = connection.cursor.return_value.__aenter__.return_value.execute
    execute.side_effect = PermissionError
    store = await init_db({"db": "existing"})
    connection.close.assert_called_once()
    assert get_store() is store
    await store.close()


async def test_cancel_during_database_ddl_closes_temporary_connection(resources):
    connection, _ = resources
    execute = connection.cursor.return_value.__aenter__.return_value.execute
    execute.side_effect = asyncio.CancelledError
    with pytest.raises(asyncio.CancelledError):
        await init_db()
    connection.close.assert_called_once()
    assert get_store() is None
    mysql_store.aiomysql.create_pool.assert_not_called()


async def test_concurrent_startup_opens_one_pool_and_old_close_does_not_detach_new(resources):
    entered, release = asyncio.Event(), asyncio.Event()

    async def slow():
        entered.set()
        await release.wait()

    MySQLStore.init_tables.side_effect = slow
    first = asyncio.create_task(init_db())
    await entered.wait()
    second = asyncio.create_task(init_db())
    await asyncio.sleep(0)
    release.set()
    old, same = await asyncio.gather(first, second)
    assert old is same
    mysql_store.aiomysql.create_pool.assert_awaited_once()
    MySQLStore.init_tables.assert_awaited_once()
    await old.close()
    new = await init_db()
    await old.close()
    assert get_store() is new
    await new.close()


@pytest.mark.parametrize("failure", [RuntimeError, asyncio.CancelledError])
async def test_startup_interrupt_still_drains_owned_resources(monkeypatch, resources, failure):
    from app import background, bootstrap
    from app.api import learning
    from app.auth import database
    from app.db.connections import ConnectionFactory
    from app.llm import factory
    from app.mcp.fastmcp_client import mcp_client_manager
    from app.rag import engine
    from app.subagent.manager import subagent_manager
    from app.workflow import plan_selection

    monkeypatch.setattr(bootstrap, "initialize_catalogs", Mock())
    monkeypatch.setattr(database, "init_auth_db", AsyncMock(side_effect=asyncio.CancelledError))
    if failure is RuntimeError:
        monkeypatch.setattr(bootstrap, "initialize_catalogs", Mock(side_effect=RuntimeError))
    closers = [
        (database, "close_auth_pool", AsyncMock()),
        (ConnectionFactory, "aclose_all", AsyncMock()),
        (background, "stop_background", AsyncMock(side_effect=RuntimeError)),
        (subagent_manager, "deactivate_all", AsyncMock()),
        (mcp_client_manager, "disconnect_all", AsyncMock()),
        (engine, "aclose_rag_engine", AsyncMock()),
        (learning, "aclose_learning_embeddings", AsyncMock()),
        (learning, "close_learning_stores", Mock()),
        (plan_selection, "reset_runtime", Mock()),
        (factory, "reset_default_router", Mock()),
    ]
    for owner, name, close in closers:
        monkeypatch.setattr(owner, name, close)
    application = FastAPI()
    with pytest.raises(failure):
        async with _single_lifespan(application):
            pytest.fail("Interrupted startup cannot serve queries")
    assert application.state.initialized is False
    assert get_store() is None
    for _, _, close in closers:
        close.assert_called_once()
        if isinstance(close, AsyncMock):
            close.assert_awaited_once()
