"""Local synthetic browser fixture; never start as a production server.

Run: python -m scripts.browser_qa_server
Only 127.0.0.1:8018, ephemeral JWT, in-memory SQLite, scripted model, no auth MySQL.
Generated test token is written only into ignored .verify_tmp_scripts/browser_auth.js.
"""

import asyncio
import json
import os
import secrets
import tempfile
from pathlib import Path
from typing import Any
from unittest.mock import patch

os.environ["JWT_SECRET"] = secrets.token_urlsafe(48)
os.environ["LLM_MOCK_MODE"] = "1"
os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "True"
os.environ["RAG_EMBEDDING_PROVIDER"] = "mock"
os.environ["DE_TRACE_DIR"] = ".verify_tmp_scripts/traces"


async def main() -> None:
    import uvicorn
    from starlette.middleware.base import RequestResponseEndpoint
    from starlette.requests import Request
    from starlette.responses import Response

    from app.api import create_app, query
    from app.auth import database
    from app.auth.security import create_access_token
    from app.bootstrap import initialize_catalogs
    from app.config.settings import settings
    from app.db.connections import ConnectionFactory, DatabaseType
    from app.llm.router import LiteLLMRouter, RouterConfig

    class Router(LiteLLMRouter):
        async def complete(
            self, messages: list[dict[str, str]], model: str | None = None,
            temperature: float = 0.0, n: int = 1, **kwargs: Any,
        ) -> dict[str, Any]:
            text = str(messages)
            if "slow_case" in text:
                await asyncio.sleep(5)
            sql = "SELECT id FROM orders ORDER BY id"
            if "empty_case" in text:
                sql = "SELECT id FROM orders WHERE id < 0"
            if "error_case" in text:
                sql = "DELETE FROM orders"
            return {"choices": [{"message": {"content": sql}}]}

    initialize_catalogs()
    router = Router(RouterConfig(), mock_mode=True)
    conn = await ConnectionFactory.create(DatabaseType.SQLITE, {}, "qa-fixture")
    conn.execute("CREATE TABLE orders (id INTEGER PRIMARY KEY)")
    conn.executemany("INSERT INTO orders VALUES (?)", [(1,), (2,), (3,)])
    conn.commit()
    Path(".verify_tmp_scripts").mkdir(exist_ok=True)
    admin_id = settings.admin_user_ids[0]

    async def read_token_state(user_id: int) -> tuple[int, int] | None:
        return (1, 0) if user_id == admin_id else None

    token = create_access_token(admin_id, "synthetic-browser-qa")
    Path(".verify_tmp_scripts/browser_auth.js").write_text(
        'localStorage.setItem("nl2sql_token", ' + json.dumps(token) + ");\n"
        'localStorage.setItem("nl2sql_user", JSON.stringify({username:"合成测试", id:1}));',
        encoding="utf-8",
    )
    app = create_app()
    counts: dict[str, int] = {}

    @app.middleware("http")
    async def count(request: Request, call_next: RequestResponseEndpoint) -> Response:
        path = request.url.path
        counts[path] = counts.get(path, 0) + 1
        return await call_next(request)

    @app.get("/qa-counts")
    async def qa_counts() -> dict[str, int]:
        return counts

    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=8018, lifespan="off"))
    with tempfile.TemporaryDirectory(prefix="qh-browser-") as temp:
        catalog = Path(temp, "metrics.yml")
        catalog.write_text(
            "version: browser-fixture-v1\nbindings:\n"
            "  - domain: ecommerce\n    database: qa-fixture\n    metrics:\n"
            "      - {name: order_count, table: orders, "
            "column: '*', aggregation: count, dimensions: []}\n",
            encoding="utf-8",
        )
        settings.metric_catalog_path = str(catalog)
        try:
            with (
                patch.object(query, "get_default_router", lambda: router),
                patch.object(database, "read_token_state", read_token_state),
            ):
                await server.serve()
        finally:
            await ConnectionFactory.aclose_all()


if __name__ == "__main__":
    asyncio.run(main())
