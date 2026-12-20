"""ClickHouse cancellation uses only the current reader and an opaque per-request ID."""

import asyncio
from functools import partial
from uuid import UUID

import httpx
import pytest

from app.db.clickhouse_source import ClickHouseConnection


def _compact(values):
    return httpx.Response(200, json={
        "meta": [{"name": f"c{i}"} for i in range(len(values))],
        "data": [values],
    })


@pytest.mark.parametrize("replacement", [False, True])
@pytest.mark.parametrize("timeout", [False, True])
async def test_cancel_preserves_identity_and_only_replaces_own_query(
    monkeypatch, replacement, timeout,
):
    requests = []
    started = asyncio.Event()

    async def respond(request):
        requests.append(request)
        if b"getSetting('readonly')" in request.content:
            return _compact([1, True, 10, int(replacement)])
        if b"FROM orders" in request.content:
            started.set()
            await asyncio.Event().wait()
        if request.content == b"SELECT 1":
            # Cleanup errors must not replace cancellation or timeout.
            return httpx.Response(403)
        return _compact([42])

    monkeypatch.setattr(
        httpx, "AsyncClient", partial(httpx.AsyncClient, transport=httpx.MockTransport(respond))
    )
    conn = await ClickHouseConnection.connect({
        "host": "127.0.0.1", "database": "fixture", "user": "reader", "password": "test-only",
    })
    try:
        if timeout:
            with pytest.raises(TimeoutError):
                await conn.query("SELECT id FROM orders", 1, 0.03)
        else:
            task = asyncio.create_task(conn.query("SELECT id FROM orders", 1, 8))
            try:
                await asyncio.wait_for(started.wait(), 2)
            finally:
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task
        assert started.is_set()
        result = await conn.query("SELECT 42", 1, 2)
        assert result["rows"] == [[42]]
        assert len(requests) == (4 if replacement else 3)
        original = requests[1]
        ids = [request.url.params["query_id"] for request in requests]
        assert all(UUID(identifier).version == 4 for identifier in ids)
        assert len(set(ids)) == 3
        if replacement:
            cleanup = requests[2]
            assert cleanup.content == b"SELECT 1"
            assert cleanup.url == original.url
            assert cleanup.headers["Authorization"] == original.headers["Authorization"]
            assert set(cleanup.url.params) == {"database", "query_id"}
        for sql in ("KILL QUERY WHERE 1", "SELECT 1 SETTINGS replace_running_query=1"):
            with pytest.raises(ValueError):
                await conn.query(sql, 1, 2)
        assert len(requests) == (4 if replacement else 3)
    finally:
        await conn.close()
