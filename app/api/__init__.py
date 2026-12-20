"""FastAPI routes for queries, schemas, domains and workbench management."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from anyio import CancelScope
from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse, Response

logger = logging.getLogger(__name__)


@asynccontextmanager
async def _single_lifespan(app: FastAPI) -> AsyncIterator[None]:
    """The sole owner of startup and awaited shutdown in all launch modes."""
    app.state.initialized = False
    try:
        await _initialize_app(app)
        app.state.initialized = True
        yield
    finally:
        app.state.initialized = False
        with CancelScope(shield=True):
            await _close_app()


async def _initialize_app(app: FastAPI) -> None:
    import asyncio

    from app.auth.database import init_auth_db
    from app.bootstrap import initialize_catalogs
    from app.db.tenant_profiles import load_tenant_query_profiles
    from app.llm.factory import get_default_router, publish_llm_router
    from app.llm.router import LiteLLMRouter, RouterConfig
    from app.rag.engine import aclose_rag_engine, get_rag_engine, initialize_rag_engine
    from app.storage.mysql_store import init_db

    initialize_catalogs()
    components = {"storage": False, "auth": False, "rag": False, "llm": False}
    app.state.components = components
    starters: list[tuple[str, Callable[[], Awaitable[object]]]] = [
        ("storage", init_db),
        ("auth", init_auth_db),
    ]
    for name, initialize in starters:
        try:
            await asyncio.wait_for(initialize(), timeout=10)
            components[name] = True
        except Exception:
            logger.warning("Startup component unavailable: %s", name, exc_info=True)
    try:
        try:
            get_rag_engine()
        except RuntimeError:
            await asyncio.wait_for(initialize_rag_engine(), timeout=10)
        components["rag"] = True
    except Exception:
        await aclose_rag_engine()
        logger.warning("RAG unavailable; schema linking will degrade explicitly", exc_info=True)
    try:
        from app.api.settings import reload_llm_router_from_db

        # An unpublished pool after failed bootstrap is not an empty settings table.
        # Never replace an unreadable deployment configuration with provider defaults.
        if not components["storage"]:
            raise RuntimeError("Storage startup did not complete")
        await asyncio.wait_for(reload_llm_router_from_db(), timeout=10)
        components["llm"] = not get_default_router().mock_mode
    except Exception:
        logger.warning("Persisted LLM settings unavailable", exc_info=True)
        # A stale or environment-built router cannot verify the persisted state.
        # Keep failure visible until a successful settings update or reload.
        publish_llm_router(LiteLLMRouter(RouterConfig(), mock_mode=True))
        components["llm"] = False
    await load_tenant_query_profiles()


async def _close_app() -> None:
    """Also called if startup fails or is cancelled before serving a request."""
    from app.api.learning import aclose_learning_embeddings, close_learning_stores
    from app.api.query import _SESSION_STORE
    from app.auth.database import close_auth_pool
    from app.background import stop_background
    from app.db.connections import ConnectionFactory
    from app.llm.factory import reset_default_router
    from app.mcp.fastmcp_client import mcp_client_manager
    from app.rag.engine import aclose_rag_engine
    from app.storage.mysql_store import get_store
    from app.subagent.manager import subagent_manager
    from app.workflow.plan_selection import reset_runtime

    closers: list[tuple[str, Callable[[], Awaitable[object]]]] = [
        ("background", stop_background),
        ("subagents", subagent_manager.deactivate_all),
        ("MCP clients", mcp_client_manager.disconnect_all),
        ("databases", ConnectionFactory.aclose_all),
        ("auth", close_auth_pool),
        ("RAG", aclose_rag_engine),
        ("learning embeddings", aclose_learning_embeddings),
    ]
    store = get_store()
    if store is not None:
        closers.append(("storage", store.close))
    for name, close in closers:
        try:
            await close()
        except Exception:
            logger.exception("Resource shutdown failed: %s", name)
    for name, reset in (
        ("learning", close_learning_stores),
        ("workflow", reset_runtime),
        ("sessions", _SESSION_STORE.clear),
        ("LLM", reset_default_router),
    ):
        try:
            reset()
        except Exception:
            logger.exception("Resource shutdown failed: %s", name)


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    from app.config.settings import settings
    from app.harness.worker_bootstrap import immutable_worker_lifespan

    if settings.shared_worker_release:
        async with immutable_worker_lifespan(app, _single_lifespan):
            yield
    else:
        async with _single_lifespan(app):
            yield


def create_app() -> FastAPI:
    """Create and configure the FastAPI application.

    Returns a fully configured FastAPI app with all routers mounted.
    """
    from app.auth.access import require_operator
    from app.auth.security import validate_jwt_config
    from app.config.settings import settings

    validate_jwt_config()

    app = FastAPI(
        title="QueryHarness",
        description="Natural Language to SQL — domain-aware, multi-LLM, multi-DB",
        version="0.1.0",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=_lifespan,
    )

    # CORS — allow standalone HTML pages (opened from filesystem) to call the API
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Register routers
    from app.api import (
        auth,
        documents,
        domains,
        feedback,
        health,
        learning,
        mcp_api,
        metrics,
        query,
        schema,
        sql_utils,
        subagents,
        workflows,
    )
    from app.api import (
        settings as settings_api,
    )

    app.include_router(health.router, tags=["Health"])
    protected = [Depends(require_operator)]
    app.include_router(query.router, dependencies=protected, prefix="/api/v1", tags=["Query"])
    app.include_router(schema.router, dependencies=protected, prefix="/api/v1", tags=["Schema"])
    app.include_router(metrics.router, dependencies=protected, prefix="/api/v1", tags=["Metrics"])
    app.include_router(domains.router, dependencies=protected, prefix="/api/v1", tags=["Domains"])
    app.include_router(auth.router, prefix="/api/v1/auth", tags=["Auth"])
    app.include_router(
        workflows.router, dependencies=protected, prefix="/api/v1", tags=["Workflows"]
    )
    app.include_router(mcp_api.router, dependencies=protected, prefix="/api/v1", tags=["MCP"])
    app.include_router(feedback.router, dependencies=protected, prefix="/api/v1", tags=["Feedback"])
    app.include_router(learning.router, dependencies=protected, prefix="/api/v1", tags=["Learning"])
    app.include_router(
        documents.router, dependencies=protected, prefix="/api/v1", tags=["Documents"]
    )
    app.include_router(
        sql_utils.router, dependencies=protected, prefix="/api/v1", tags=["SQL Utils"]
    )
    app.include_router(
        settings_api.router, dependencies=protected, prefix="/api/v1", tags=["Settings"]
    )
    app.include_router(
        subagents.router, dependencies=protected, prefix="/api/v1", tags=["Subagents"]
    )

    from app.api.frontend import register_frontend
    from app.auth.avatars import load_avatar

    register_frontend(app)

    # Avatar static files → /avatars/{filename}
    @app.get("/avatars/{filename}", include_in_schema=False)
    def avatar_file(filename: str) -> Response:
        avatar = load_avatar(auth._AVATAR_DIR, filename)
        if avatar is None:
            return PlainTextResponse("Not Found", status_code=404)
        content, mime = avatar
        return Response(content, media_type=mime, headers={
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; sandbox",
        })

    return app
