"""TTL, read-only session projections, per-session sequencing and SSE teardown."""

import asyncio
from datetime import datetime, timedelta

import pytest
from fastapi import HTTPException
from starlette.requests import ClientDisconnect

from app.api import create_app, query
from app.config.settings import settings
from app.db.runtime import gate_locked
from app.harness.session_keys import session_gate
from app.storage.shared_sessions import SessionConflictError
from app.workflow import query_service
from app.workflow.contracts import QueryCapacityError


@pytest.fixture(autouse=True)
def clean_sessions(monkeypatch):
    monkeypatch.setattr(query, "_SESSION_STORE", {})


def _turn(sql):
    return {"timestamp": datetime.now().isoformat(), "nl_input": "list", "sql": sql}


def test_stream_contract_describes_actual_response_type():
    operation = create_app().openapi()["paths"]["/api/v1/query/stream"]["post"]
    assert set(operation["requestBody"]["content"]) == {"application/json"}
    assert set(operation["responses"]["200"]["content"]) == {"text/event-stream"}


async def test_ttl_applies_to_all_read_and_mutation_paths(monkeypatch):
    monkeypatch.setattr(settings, "session_ttl_seconds", 1)
    for endpoint, args in [
        (query.get_session, ()),
        (query.get_session_versions, ()),
        (query.diff_versions, (1, 1)),
        (query.branch_from_version, (1,)),
        (query.rollback_to_version, (1,)),
    ]:
        session = query._get_or_create_session("old")
        query.append_session_turn(session, _turn("SELECT 1"))
        session["updated_at"] = (datetime.now() - timedelta(hours=1)).isoformat()
        with pytest.raises(HTTPException) as exc:
            await endpoint("old", *args)
        assert exc.value.status_code == 404

    fresh = query._get_or_create_session("old")
    assert fresh["turns"] == []


async def test_locked_session_is_never_evicted_or_allowed_to_exceed_capacity(monkeypatch):
    monkeypatch.setattr(settings, "session_max_entries", 1)
    async with session_gate("active"):
        session = query._get_or_create_session("active")
        with pytest.raises(QueryCapacityError):
            query._get_or_create_session("excess")
        assert list(query._SESSION_STORE) == ["active"]
        session["updated_at"] = (datetime.now() - timedelta(days=1)).isoformat()
        with pytest.raises(HTTPException):
            await query.get_session("active")
        assert query._SESSION_STORE["active"] is session
        with pytest.raises(QueryCapacityError):
            query._get_or_create_session("excess")

    query._get_or_create_session("new")
    assert list(query._SESSION_STORE) == ["new"]


@pytest.mark.parametrize("mutate", [query.rollback_to_version, query.branch_from_version])
async def test_version_changes_wait_for_queries_and_preserve_following_turns(monkeypatch, mutate):
    monkeypatch.setattr(settings, "session_max_turns", 2)
    session = query._get_or_create_session("history")
    for sql in ["SELECT 1", "SELECT 2"]:
        query.append_session_turn(session, _turn(sql))
    for _ in range(2):
        assert (await query.get_session_versions("history"))["total"] == 2
        assert (await query.diff_versions("history", 1, 2))["lines_added"] == 1
        assert "versions" not in session
    async with session_gate("history"):
        writer = asyncio.create_task(mutate("history", 1))
        await asyncio.sleep(0)
        assert not writer.done()
    assert (await writer)["new_version"]["version_number"] == 3
    query.append_session_turn(session, _turn("SELECT 3"))
    history = (await query.get_session_versions("history"))["versions"]
    assert [v["sql_text"] for v in history] == ["SELECT 1", "SELECT 2", "SELECT 1", "SELECT 3"]
    assert history[-1]["parent_version"] == 3
    assert session["current_version"] == 4
    assert len(session["turns"]) == 2
    monkeypatch.setattr(settings, "session_max_versions", 4)
    with pytest.raises(SessionConflictError):
        await query._load_query_session("history")
    with pytest.raises(SessionConflictError):
        query.append_session_turn(session, _turn("SELECT 4"))
    assert session["turns"][-1]["sql"] == "SELECT 3"


@pytest.mark.parametrize("version", ["2.3", "2.4"])
async def test_disconnect_drains_producer_and_releases_admission(monkeypatch, version):
    monkeypatch.setattr(settings, "max_concurrent_queries", 1)
    first_frame = asyncio.Event()
    stopped = asyncio.Event()
    attempts = []

    async def run(body, emit, **kwargs):
        attempts.append(body.nl_text)
        try:
            for _ in range(128):
                await emit("progress", {"session_id": body.session_id})
            await asyncio.Event().wait()
        finally:
            await asyncio.sleep(0)
            stopped.set()

    monkeypatch.setattr(query_service, "_run_query", run)
    response = await query.submit_query_stream(
        query.QueryRequest(nl_text="request", session_id="stream")
    )

    async def send(message):
        if message["type"] == "http.response.body":
            first_frame.set()
            if version == "2.4":
                raise OSError("client connection lost")
            await asyncio.Event().wait()

    async def receive():
        await first_frame.wait()
        return {"type": "http.disconnect"}

    scope = {"type": "http", "asgi": {"spec_version": version}}
    async with asyncio.timeout(5):
        if version == "2.4":
            with pytest.raises(ClientDisconnect):
                await response(scope, receive, send)
        else:
            await response(scope, receive, send)

    assert attempts == ["request"]
    assert stopped.is_set()
    assert not gate_locked("query-admission")
    assert not gate_locked(("session", "stream"))
