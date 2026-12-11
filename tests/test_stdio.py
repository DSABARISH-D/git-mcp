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
            self.assertTrue({"repository_overview", "recent_commits"} <= tools.keys())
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

    async def test_invalid_calls_are_recoverable(self):
        async with offline_session() as session:
            for args in ({"limit": 0}, {"limit": 21}, {"page": -1}, {"ref": ""}, {"ref": "missing"}):
                with self.subTest(args=args):
                    result = await session.call_tool("recent_commits", args)
                    self.assertTrue(result.isError)
            valid = await session.call_tool("recent_commits", {"ref": "main"})
            self.assertFalse(valid.isError)
            self.assertEqual(len(valid.structuredContent["commits"]), 3)
