"""An MCP client for browsing code, comparing revisions and checking open work."""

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


async def show_triage(session: ClientSession, live: bool) -> int:
    status = 0
    draft_labels = {True: " [draft]", False: " [open]", None: " [draft status unknown]"}
    for tool, field, heading in (
        ("list_open_issues", "issues", "Open issues"),
        ("list_open_pull_requests", "pull_requests", "Open pull requests"),
    ):
        result = await session.call_tool(tool, {"limit": 5})
        if result.isError:
            print(f"{heading} · {printable(result.content[0].text)}", file=sys.stderr)
            status = 1
            continue
        data = result.structuredContent
        print(f"{heading} · {data['repository']} · page {data['page']}")
        if not data[field]:
            print("  No entries on this page.")
        for item in data[field]:
            draft = draft_labels[item["draft"]] if "draft" in item else ""
            labels = ", ".join(item["labels"]) or "no labels"
            print(f"  #{item['number']} {printable(item['title'])}{draft}")
            print(f"    {printable(labels)} · updated {item['updated_at']}")
            if live:
                print(f"    {item['url']}")
        if data["next_page"] is not None:
            print(f"  Continue with {tool}(page={data['next_page']}, limit=5).")
    return status


def line_counts(item: dict) -> str:
    additions = item["additions"] if item["additions"] is not None else "?"
    deletions = item["deletions"] if item["deletions"] is not None else "?"
    return f"+{additions} -{deletions}"


async def show_comparison(session: ClientSession, base: str, head: str, live: bool) -> int:
    result = await session.call_tool("compare_refs", {"base": base, "head": head})
    if result.isError:
        print(printable(result.content[0].text), file=sys.stderr)
        return 1
    data = result.structuredContent
    print(f"{data['repository']} · {printable(base)}...{printable(head)} · {data['status']}")
    print(f"{data['ahead_by']} ahead, {data['behind_by']} behind · merge base {data['merge_base_sha'][:7]}")
    for reason in data["partial_reasons"]:
        print(f"Partial comparison · {reason}")
    totals = data["totals"]
    print(
        f"Files shown {totals['file_count']} · {line_counts(totals)} · "
        f"Renames {totals['renames']} · Likely tests {totals['likely_tests']}"
    )
    for group in data["directories"]:
        print(f"  {printable(group['directory'])}/  {line_counts(group['totals'])}")
        for file in group["files"]:
            name = file["path"].rsplit("/", 1)[-1]
            if file["previous_path"]:
                name = f"{file['previous_path']} -> {file['path']}"
            test = " [likely test]" if file["likely_test"] else ""
            print(f"    {file['status']}  {printable(name)}  {line_counts(file)}{test}")
    if live:
        print(data["url"])
    return 0


async def walkthrough(
    live: bool, path: str | None = None, ref: str | None = None, *,
    triage: bool = False, compare: tuple[str, str] | None = None,
) -> int:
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
            if compare:
                return await show_comparison(session, compare[0], compare[1], live)
            if triage:
                return await show_triage(session, live)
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
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--triage", action="store_true", help="Show current open issues and pull requests.")
    mode.add_argument("--compare", nargs=2, metavar=("BASE", "HEAD"),
                      help="Compare two branches or commits (try main review in the demo).")
    args = parser.parse_args()
    if (args.triage or args.compare) and (args.preview is not None or args.ref is not None):
        parser.error("--ref and --preview apply only to code browsing.")
    compare = tuple(args.compare) if args.compare else None
    raise SystemExit(asyncio.run(
        walkthrough(args.live, args.preview, args.ref, triage=args.triage, compare=compare)
    ))


if __name__ == "__main__":
    main()
