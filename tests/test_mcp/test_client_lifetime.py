"""Client session lifetime spans real stdio operations on multiple caller tasks."""

import asyncio
import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path

import pytest

from app.mcp import fastmcp_client
from app.mcp.fastmcp_client import MCPClientConnection, MCPClientManager
from app.mcp.transport import MCPTransportConfig
from app.models.mcp import MCPServerConfig


async def test_stdio_discovery_calls_failures_and_repeatable_shutdown(tmp_path):
    manager = MCPClientManager()
    log = tmp_path / "lifetime.log"
    config = MCPServerConfig(name="fixture", server_type="external", transport="stdio")
    transport = MCPTransportConfig(
        transport="stdio",
        command=sys.executable,
        args=[str(Path(__file__).with_name("stdio_client_worker.py")), str(log)],
        env={"PYTHONUTF8": "1", "LLM_MOCK_MODE": "1", "LITELLM_LOCAL_MODEL_COST_MAP": "True"},
        timeout=60,
    )
    manager.register_server(config, transport)
    connection = manager.get_connection("fixture")
    try:
        for _ in range(2):
            first, second = await asyncio.gather(
                manager.connect("fixture"), manager.connect("fixture")
            )
            assert first is second is connection
            assert connection.is_connected
            with pytest.raises(RuntimeError, match="disconnect"):
                manager.register_server(config, transport)
            with pytest.raises(RuntimeError, match="disconnect"):
                manager.unregister_server("fixture")
            with pytest.raises(RuntimeError, match="disconnect"):
                manager.reset()
            tools = await manager.list_tools("fixture")
            assert tools[0].name == "add" and "left" in tools[0].input_schema["properties"]
            result = await manager.call_tool("fixture", "add", {"left": 2, "right": 3})
            assert not result.is_error and result.content[0].text == "5"
            invalid = await manager.call_tool("fixture", "add", {"left": "invalid"})
            assert invalid.is_error and connection.is_connected
            resources = await manager.list_resources("fixture")
            assert resources[0].uri == "fixture://local/value"
            value = await manager.read_resource("fixture", resources[0].uri)
            assert value.contents[0].text == "local-value"
            prompt = await manager.get_prompt("fixture", "greet", {"name": "reader"})
            assert prompt.messages[0].content.text == "Hello reader"
            await asyncio.gather(manager.disconnect("fixture"), manager.disconnect_all())
            assert not connection.is_connected
    finally:
        await manager.disconnect_all()
    manager.unregister_server("fixture")
    records = [line.split() for line in log.read_text(encoding="utf-8").splitlines()]
    assert [action for action, _ in records] == ["start", "stop"] * 2
    assert all(int(pid) != os.getpid() for _, pid in records)
    assert records[0][1] == records[1][1] and records[2][1] == records[3][1]


@pytest.mark.parametrize("failure", ["exception", "timeout", "cancellation"])
async def test_interrupted_initialization_closes_in_the_owner_task(monkeypatch, failure):
    opened = asyncio.Event()
    exited = asyncio.Event()

    @asynccontextmanager
    async def blocked(config):
        owner = asyncio.current_task()
        try:
            opened.set()
            if failure == "exception":
                raise RuntimeError("sensitive transport configuration")
            await asyncio.Event().wait()
            yield None, None
        finally:
            await asyncio.sleep(0)
            assert asyncio.current_task() is owner
            exited.set()

    monkeypatch.setattr(fastmcp_client, "create_transport", blocked)
    connection = MCPClientConnection(
        MCPServerConfig(name="local", server_type="external"),
        MCPTransportConfig(timeout=0.05 if failure == "timeout" else 5),
    )
    task = asyncio.create_task(connection.connect())
    await opened.wait()
    if failure == "cancellation":
        task.cancel()
    expected = asyncio.CancelledError if failure == "cancellation" else ConnectionError
    with pytest.raises(expected) as exc:
        await asyncio.wait_for(task, timeout=2)
    assert "sensitive" not in str(exc.value)
    assert exited.is_set()
    assert not connection.is_connected
    await connection.disconnect()
