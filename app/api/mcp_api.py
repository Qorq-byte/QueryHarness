"""Operator API for registered MCP metadata and explicitly bound local capabilities."""

from __future__ import annotations

import json
from contextlib import suppress
from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, ValidationError, field_validator

from app.config.settings import settings
from app.mcp import local_catalog
from app.mcp.registry import mcp_registry
from app.models.mcp import MCPServerConfig

router = APIRouter()
_STOPPED_SERVERS_FILE = Path("data/mcp_stopped_servers.json")


def _load_stopped_servers() -> set[str]:
    """Fail closed on corrupt state rather than silently enabling every tool."""
    try:
        names = json.loads(_STOPPED_SERVERS_FILE.read_text(encoding="utf-8"))
        if not isinstance(names, list) or not all(isinstance(item, str) for item in names):
            raise ValueError
        return set(names)
    except FileNotFoundError:
        return set()
    except (OSError, ValueError, RecursionError):
        raise HTTPException(503, "无法读取 MCP 启停状态，请检查本地配置") from None


def _save_stopped_servers(names: set[str]) -> None:
    """Replace a complete file in one operation, before changing the registry."""
    pending = None
    try:
        directory = _STOPPED_SERVERS_FILE.parent
        directory.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(
            mode="w", dir=directory, encoding="utf-8", prefix=".mcp-", delete=False
        ) as stream:
            pending = Path(stream.name)
            json.dump(sorted(names), stream, ensure_ascii=False)
        pending.replace(_STOPPED_SERVERS_FILE)
    except OSError:
        if pending is not None:
            with suppress(OSError):
                pending.unlink(missing_ok=True)
        raise HTTPException(503, "无法保存 MCP 启停状态，原配置已保留") from None


def _server(name: str) -> MCPServerConfig:
    try:
        return mcp_registry.get(name)
    except KeyError:
        raise HTTPException(404, "未注册此 MCP 服务") from None


def _enabled(server: MCPServerConfig, stopped: set[str]) -> bool:
    return server.name not in stopped and server.status != "inactive"


def _entry(server: MCPServerConfig, stopped: set[str]) -> dict[str, Any]:
    enabled = _enabled(server, stopped)
    return {
        "name": server.name,
        "server_type": server.server_type,
        "transport": server.transport,
        "host": server.host,
        "port": server.port,
        "tool_count": len(server.tools),
        "resource_count": len(server.resources),
        "description": server.metadata.get("description", ""),
        "last_health_check": (
            server.last_health_check.isoformat() if server.last_health_check else None
        ),
        "enabled": enabled,
        "catalog_status": "registered" if enabled else "disabled",
        "kind": "builtin" if local_catalog.builtin(server) else "external",
        "remote_checked": False,
        "status": "running" if enabled and server.status == "active" else "stopped",
    }


def _tools(server: MCPServerConfig) -> list[dict[str, Any]]:
    return [
        {
            "name": tool.name,
            "description": tool.description,
            "input_schema": tool.input_schema,
            "implemented": local_catalog.builtin(server) and tool.name in local_catalog.TOOLS,
        }
        for tool in server.tools
    ]


def _resources(server: MCPServerConfig) -> list[dict[str, Any]]:
    return [
        {
            "uri": item.uri,
            "description": item.description,
            "content_type": item.content_type,
            "implemented": local_catalog.builtin(server) and item.uri in local_catalog.RESOURCES,
        }
        for item in server.resources
    ]


class RegisterServerRequest(BaseModel):
    """Metadata registration never configures a client, process or network request."""

    name: str = Field(min_length=1, max_length=128, pattern=r"^[\w .-]+$")
    server_type: Literal["database", "knowledge", "vector", "learning", "external"] = "external"
    transport: Literal["sse", "stdio"] = "sse"
    host: str = Field(default="127.0.0.1", max_length=255, pattern=r"^[\w.:\[\]-]+$")
    port: int = Field(default=8080, ge=1, le=65535)
    description: str = Field(default="", max_length=512)

    @field_validator("name")
    @classmethod
    def _usable_name(cls, value: str) -> str:
        name = value.strip()
        if name in {"", ".", ".."}:
            raise ValueError("Invalid server name")
        return name


class CallToolRequest(BaseModel):
    arguments: dict[str, Any] = Field(default_factory=dict)


@router.get("/mcp/servers")
async def list_mcp_servers() -> dict[str, Any]:
    stopped = _load_stopped_servers()
    servers = [_entry(server, stopped) for server in mcp_registry.list_all()]
    return {
        "servers": servers,
        "total": len(servers),
        "scope": "local_catalog",
        "configuration_read_only": bool(settings.shared_worker_release),
    }


@router.get("/mcp/servers/{name}")
async def get_mcp_server(name: str) -> dict[str, Any]:
    server = _server(name)
    entry = _entry(server, _load_stopped_servers())
    return {
        **entry,
        "status": server.status if entry["enabled"] else "inactive",
        "tools": _tools(server),
        "resources": _resources(server),
    }


@router.post("/mcp/servers/register", status_code=201)
async def register_mcp_server(body: RegisterServerRequest) -> dict[str, Any]:
    name = body.name
    if name in mcp_registry.list_names() or any(
        item.name == name for item in local_catalog.BUILTINS
    ):
        raise HTTPException(409, "该 MCP 服务已注册或使用内置名称")
    server = MCPServerConfig(
        name=name, server_type=body.server_type, transport=body.transport,
        host=body.host, port=body.port, metadata={"description": body.description},
    )
    entry = _entry(server, _load_stopped_servers())
    mcp_registry.register(server)
    return {
        **entry,
        "status": "registered",
        "registered_at": server.registered_at.isoformat(),
        "registration_scope": "process",
    }


@router.delete("/mcp/servers/{name}")
async def remove_mcp_server(name: str) -> dict[str, Any]:
    if local_catalog.builtin(_server(name)):
        raise HTTPException(409, "内置能力请使用停用操作")
    stopped = _load_stopped_servers()
    if name in stopped:
        _save_stopped_servers(stopped - {name})
    mcp_registry.unregister(name)
    return {"status": "removed", "name": name}


def _set_enabled(name: str, enabled: bool) -> dict[str, Any]:
    server = _server(name)
    stopped = _load_stopped_servers()
    updated = stopped - {name} if enabled else stopped | {name}
    if updated != stopped:
        _save_stopped_servers(updated)
    server.status = "active" if enabled else "inactive"
    server.last_health_check = None
    status = "started" if enabled else "stopped"
    return {
        "status": status,
        "name": name,
        "enabled": enabled,
        "remote_checked": False,
        f"{status}_at": datetime.now().isoformat(),
    }


@router.post("/mcp/servers/{name}/stop")
async def stop_mcp_server(name: str) -> dict[str, Any]:
    return _set_enabled(name, False)


@router.post("/mcp/servers/{name}/start")
async def start_mcp_server(name: str) -> dict[str, Any]:
    return _set_enabled(name, True)


@router.get("/mcp/servers/{name}/tools")
async def list_mcp_server_tools(name: str) -> dict[str, Any]:
    tools = _tools(_server(name))
    return {"name": name, "tools": tools, "total": len(tools)}


@router.get("/mcp/servers/{name}/resources")
async def list_mcp_server_resources(name: str) -> dict[str, Any]:
    resources = _resources(_server(name))
    return {"name": name, "resources": resources, "total": len(resources)}


async def _invoke(
    server: MCPServerConfig, handler: local_catalog.Handler | None, arguments: dict[str, Any]
) -> dict[str, Any]:
    if not _enabled(server, _load_stopped_servers()):
        raise HTTPException(409, "该 MCP 服务已停用")
    if handler is None or not local_catalog.builtin(server):
        raise HTTPException(501, "该能力尚未绑定本地处理程序")
    try:
        return await handler(**arguments)
    except ValidationError:
        raise HTTPException(422, "调用参数与工具定义不符") from None
    except HTTPException as exc:
        if exc.status_code < 500:
            raise
        raise HTTPException(503, "本地依赖不可用") from None
    except Exception:
        raise HTTPException(503, "本地能力调用失败") from None


@router.post("/mcp/tools/{tool_id}/call")
async def call_mcp_tool(tool_id: str, body: CallToolRequest) -> dict[str, Any]:
    servers = [
        s for s in mcp_registry.list_all() if any(tool.name == tool_id for tool in s.tools)
    ]
    if not servers:
        raise HTTPException(404, "未注册此 MCP 工具")
    if len(servers) != 1:
        raise HTTPException(409, "多个服务提供同名工具，无法确定调用目标")
    server = servers[0]
    result = await _invoke(server, local_catalog.TOOLS.get(tool_id), body.arguments)
    return {
        "status": "error" if result.get("status") == "error" else "ok",
        "tool": tool_id,
        "server": server.name,
        "result": result,
    }


def _match_resource(template: str, uri: str) -> dict[str, str] | None:
    """Match entire URI segments. Partial prefixes never select resources."""
    parts, supplied = template.split("/"), uri.split("/")
    if len(parts) != len(supplied):
        return None
    arguments: dict[str, str] = {}
    for part, value in zip(parts, supplied, strict=True):
        if part.startswith("{") and part.endswith("}"):
            if not value or value in {".", ".."} or "{" in value or "}" in value:
                return None
            arguments[part[1:-1]] = value
        elif part != value:
            return None
    return arguments


@router.get("/mcp/resources/{resource_uri:path}")
async def read_mcp_resource(resource_uri: str) -> dict[str, Any]:
    matches = [
        (server, item, arguments)
        for server in mcp_registry.list_all()
        for item in server.resources
        if (arguments := _match_resource(item.uri, resource_uri)) is not None
    ]
    if not matches:
        raise HTTPException(404, "未匹配 MCP 资源，请提供完整 URI")
    if len(matches) != 1:
        raise HTTPException(409, "多个服务提供同一资源，无法确定读取目标")
    server, item, arguments = matches[0]
    content = await _invoke(server, local_catalog.RESOURCES.get(item.uri), arguments)
    return {
        "status": "ok", "uri": resource_uri, "server": server.name,
        "description": item.description, "content": content,
    }


@router.post("/mcp/servers/{name}/health")
async def check_mcp_server_health(name: str) -> dict[str, Any]:
    server = _server(name)
    if not _enabled(server, _load_stopped_servers()):
        status, message = "inactive", "本地目录已停用此服务。"
    else:
        try:
            ready, message = await local_catalog.check_dependencies(server)
            status = "active" if ready else "error"
        except Exception:
            status, message = "error", "无法检查本地依赖，请检查服务配置。"
    mcp_registry.update_health(name, status)
    return {
        "name": name, "status": status,
        "check_scope": "local_catalog", "remote_checked": False,
        "checked_at": datetime.now().isoformat(), "message": message,
    }
