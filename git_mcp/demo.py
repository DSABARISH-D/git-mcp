"""A small MCP client that explores a repository at a single commit."""

import argparse
import asyncio
import os
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


def printable(value: str) -> str:
    """Keep terminal control characters out of repository text."""
    return "".join(c if c.isprintable() else " " for c in value)


async def show_files(session: ClientSession, ref: str, path: str | None, live: bool) -> int:
    parent = path.rpartition("/")[0] if path else ""
    listing = await session.call_tool("list_directory", {"path": parent, "ref": ref})
    if listing.isError:
        print(printable(listing.content[0].text), file=sys.stderr)
        return 1
    data = listing.structuredContent
    entries = data["entries"]
    names = [item["path"] + ("/" if item["kind"] == "directory" else "") for item in entries]
    suffix = " …" if data["truncated"] else ""
    print(f"Files at {ref[:7]}: {printable(', '.join(names))}{suffix}")
    if path is None:
        path = next(
            (e["path"] for e in entries if e["kind"] == "file" and e["path"].lower() == "readme.md"),
            None,
        )
        if path is None:
            print("Use --preview PATH to choose a text file.")
            return 0
    preview = await session.call_tool(
        "preview_file", {"path": path, "ref": ref, "max_chars": 300}
    )
    if preview.isError:
        print(printable(preview.content[0].text), file=sys.stderr)
        return 1
    file = preview.structuredContent
    suffix = " (truncated)" if file["truncated"] else ""
    print(f"{printable(path)} · {file['size_bytes']} bytes · {file['sha'][:7]}{suffix}")
    if live:
        print(file["url"])
    for line in file["text"].splitlines():
        print(("  | " + printable(line)).rstrip())
    return 0


async def walkthrough(live: bool, path: str | None = None, ref: str | None = None) -> int:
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
            history = await session.call_tool("recent_commits", {"limit": 3, "ref": ref})
            if history.isError:
                print(printable(history.content[0].text), file=sys.stderr)
                return 1
            commits = history.structuredContent["commits"]
            if not commits:
                print("No commits yet.")
                return 0
            for commit in commits:
                subject = printable(commit["subject"])
                author = printable(commit["author"])
                print(f"  {commit['sha'][:7]}  {subject} ({author})")
                if live:
                    print(f"           {commit['url']}")
            return await show_files(session, commits[0]["sha"], path, live)


def main() -> None:
    parser = argparse.ArgumentParser(description="Start an MCP client and print a repository summary.")
    parser.add_argument("--live", action="store_true", help="Use the configured GitHub repository.")
    parser.add_argument("--preview", metavar="PATH", help="Preview a file and list its directory.")
    parser.add_argument("--ref", help="Choose a branch or commit (try before-fix in the demo).")
    args = parser.parse_args()
    raise SystemExit(asyncio.run(walkthrough(args.live, args.preview, args.ref)))


if __name__ == "__main__":
    main()
