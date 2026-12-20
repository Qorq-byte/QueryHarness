"""Minimal separate process for transport ownership tests. No application or network."""

import os
import sys
from pathlib import Path

from fastmcp import FastMCP

server = FastMCP("local-client-test")


@server.tool
async def add(left: int, right: int) -> int:
    return left + right


@server.resource("fixture://local/value")
async def resource() -> str:
    return "local-value"


@server.prompt
async def greet(name: str) -> str:
    return f"Hello {name}"


if __name__ == "__main__":
    log = Path(sys.argv[1])
    with log.open("a", encoding="utf-8") as output:
        print("start", os.getpid(), file=output, flush=True)
        try:
            server.run(transport="stdio", show_banner=False)
        finally:
            print("stop", os.getpid(), file=output, flush=True)
