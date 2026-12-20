"""Run the QueryHarness API and compiled frontend on APP_HOST and APP_PORT.

The FastAPI lifespan owns all catalog registration, initialization and shutdown.
"""

import asyncio

import uvicorn


async def run_api():
    """Start the FastAPI server."""
    # FastAPI lifespan owns initialization and shutdown for every launch mode.
    from app.config.settings import settings

    config = uvicorn.Config(
        "app.api:create_app",
        host=settings.app_host,
        port=settings.app_port,
        reload=False,
        log_level="info",
        factory=True,
        limit_concurrency=64,
    )
    server = uvicorn.Server(config)
    await server.serve()


async def main():
    """Main entry point — starts the FastAPI server."""
    await run_api()


if __name__ == "__main__":
    asyncio.run(main())
