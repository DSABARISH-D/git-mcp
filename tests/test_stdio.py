"""Launch a separate server process, then use the SDK's MCP client on its pipes."""

import asyncio
import sys
import unittest
from contextlib import asynccontextmanager

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


@asynccontextmanager
async def offline_session():
    params = StdioServerParameters(command=sys.executable, args=["-m", "git_mcp", "--demo"])
    async with asyncio.timeout(25):
        async with stdio_client(params) as (reader, writer):
            async with ClientSession(reader, writer) as session:
                await session.initialize()
                yield session


class StdioTests(unittest.IsolatedAsyncioTestCase):
    async def test_discovery_and_real_tool_calls(self):
        async with offline_session() as session:
            tools = {t.name: t for t in (await session.list_tools()).tools}
            required = {
                "repository_overview", "recent_commits", "list_directory", "preview_file",
                "list_open_issues", "list_open_pull_requests", "compare_refs",
            }
            self.assertTrue(required <= tools.keys())
            for tool in tools.values():
                self.assertTrue(tool.annotations.readOnlyHint)
                self.assertNotIn("token", tool.inputSchema["properties"])
            history = tools["recent_commits"]
            self.assertEqual(history.inputSchema["properties"]["limit"]["maximum"], 20)
            self.assertIn("commits", history.outputSchema["properties"])
            overview = await session.call_tool("repository_overview")
            self.assertFalse(overview.isError)
            self.assertEqual(overview.structuredContent["source"], "demo")
            self.assertEqual(overview.structuredContent["default_branch"], "main")
            page = await session.call_tool("recent_commits", {"limit": 2})
            self.assertFalse(page.isError)
            self.assertEqual(len(page.structuredContent["commits"]), 2)
            self.assertEqual(page.structuredContent["next_page"], 2)

    async def test_compare_refs_over_stdio(self):
        async with offline_session() as session:
            for args in (
                {"base": "main"}, {"base": "", "head": "main"},
                {"base": "main", "head": "x" * 201}, {"base": "missing", "head": "main"},
            ):
                with self.subTest(args=args):
                    self.assertTrue((await session.call_tool("compare_refs", args)).isError)
            result = await session.call_tool("compare_refs", {"base": "main", "head": "review"})
            self.assertFalse(result.isError)
            data = result.structuredContent
            self.assertEqual(data["source"], "demo")
            self.assertEqual(data["totals"]["renames"], 1)
            self.assertEqual(data["totals"]["likely_tests"], 1)
            self.assertEqual(data["directories"][0]["files"][0]["previous_path"], "src/loans.py")
            alias = await session.call_tool("compare_refs", {"base": "main", "head": data["base_sha"]})
            self.assertFalse(alias.isError)
            self.assertEqual(alias.structuredContent["status"], "identical")

    async def test_triage_through_mcp_and_recover_after_bad_inputs(self):
        async with offline_session() as session:
            for name in ("list_open_issues", "list_open_pull_requests"):
                for args in ({"limit": 0}, {"limit": 21}, {"page": 0}):
                    with self.subTest(name=name, args=args):
                        self.assertTrue((await session.call_tool(name, args)).isError)
            issues = await session.call_tool("list_open_issues", {"limit": 2})
            pulls = await session.call_tool("list_open_pull_requests", {"limit": 2})
            self.assertFalse(issues.isError)
            self.assertFalse(pulls.isError)
            first = issues.structuredContent
            self.assertEqual(first["source"], "demo")
            self.assertEqual([row["number"] for row in first["issues"]], [11])
            self.assertEqual(first["next_page"], 2)
            self.assertEqual([row["draft"] for row in pulls.structuredContent["pull_requests"]],
                             [True, False])
            last = await session.call_tool("list_open_issues", {"limit": 2, "page": first["next_page"]})
            self.assertEqual(last.structuredContent["issues"][0]["number"], 7)
            self.assertIsNone(last.structuredContent["next_page"])

    async def test_browse_then_preview_at_the_same_commit(self):
        async with offline_session() as session:
            result = await session.call_tool("list_directory", {"path": "src"})
            self.assertFalse(result.isError)
            folder = result.structuredContent
            entry = folder["entries"][0]
            result = await session.call_tool("preview_file", {
                "path": entry["path"], "ref": folder["commit_sha"], "max_chars": 6,
            })
            self.assertFalse(result.isError)
            file = result.structuredContent
            self.assertEqual(file["source"], "demo")
            self.assertEqual(file["text"], "def is")
            self.assertTrue(file["truncated"])
            self.assertEqual(file["sha"], entry["sha"])
            self.assertIn(folder["commit_sha"], file["url"])

    async def test_browse_limits_and_recovery(self):
        async with offline_session() as session:
            for args in ({"limit": 0}, {"limit": 101}, {"offset": -1}, {"path": "../src"}):
                with self.subTest(args=args):
                    self.assertTrue((await session.call_tool("list_directory", args)).isError)
            for args in (
                {}, {"path": ""}, {"path": "missing.txt"}, {"path": "src/loans.py", "max_chars": 0},
                {"path": "src/loans.py", "max_chars": 8001},
            ):
                with self.subTest(args=args):
                    self.assertTrue((await session.call_tool("preview_file", args)).isError)
            result = await session.call_tool("preview_file", {"path": "README.md"})
            self.assertFalse(result.isError)
            self.assertTrue(result.structuredContent["text"].startswith("# Campus Library"))

    async def test_invalid_calls_are_recoverable(self):
        async with offline_session() as session:
            for args in ({"limit": 0}, {"limit": 21}, {"page": -1}, {"ref": ""}, {"ref": "missing"}):
                with self.subTest(args=args):
                    result = await session.call_tool("recent_commits", args)
                    self.assertTrue(result.isError)
            valid = await session.call_tool("recent_commits", {"ref": "main"})
            self.assertFalse(valid.isError)
            self.assertEqual(len(valid.structuredContent["commits"]), 3)
