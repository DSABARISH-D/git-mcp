"""An actual MCP client that starts the server and asks it two questions."""

import argparse
import asyncio
import os
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


def printable(value: str) -> str:
    """Keep terminal control characters out of repository text."""
    return "".join(c if c.isprintable() else " " for c in value)


async def walkthrough(live: bool) -> int:
    env = {}
    args = ["-m", "git_mcp"]
    if live:
        env = {k: os.environ[k] for k in ("GIT_MCP_REPO", "GIT_MCP_TOKEN") if k in os.environ}
    else:
        args.append("--demo")
    params = StdioServerParameters(command=sys.executable, args=args, env=env)
    async with stdio_client(params) as (reader, writer):
        async with ClientSession(reader, writer) as session:
            await session.initialize()
            tools = await session.list_tools()
            print("Live GitHub" if live else "Offline demo (fictional repository)")
            print("Tools:", ", ".join(t.name for t in tools.tools))
            overview = await session.call_tool("repository_overview")
            if overview.isError:
                print(printable(overview.content[0].text), file=sys.stderr)
                return 1
            repo = overview.structuredContent
            language = repo["language"] or "unclassified"
            print(printable(f"{repo['repository']} · {language} · {repo['default_branch']}"))
            history = await session.call_tool("recent_commits", {"limit": 3})
            if history.isError:
                print(printable(history.content[0].text), file=sys.stderr)
                return 1
            commits = history.structuredContent["commits"]
            if not commits:
                print("No commits yet.")
            for commit in commits:
                subject = printable(commit["subject"])
                author = printable(commit["author"])
                print(f"  {commit['sha'][:7]}  {subject} ({author})")
                if live:
                    print(f"           {commit['url']}")
            return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Start an MCP client and print a repository summary.")
    parser.add_argument("--live", action="store_true", help="Use the configured GitHub repository.")
    args = parser.parse_args()
    raise SystemExit(asyncio.run(walkthrough(args.live)))


if __name__ == "__main__":
    main()
