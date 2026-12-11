import argparse
import asyncio
import os

from .github import DEFAULT_REPOSITORY, connect
from .server import create_server


async def serve(demo: bool) -> None:
    async with connect(
        os.getenv("GIT_MCP_REPO", DEFAULT_REPOSITORY),
        os.getenv("GIT_MCP_TOKEN"),
        demo=demo,
    ) as github:
        await create_server(github).run_stdio_async()


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the GitHub MCP server over stdio.")
    parser.add_argument("--demo", action="store_true", help="Use fictional data without network access.")
    args = parser.parse_args()
    try:
        asyncio.run(serve(args.demo))
    except ValueError as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
