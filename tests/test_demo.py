"""Check the command-line client, its separate MCP server and review failure paths."""

import io
import os
import subprocess
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import AsyncMock, patch

from mcp.types import CallToolResult

from git_mcp import demo
from git_mcp.comparison import compare_refs
from git_mcp.github import connect


def run_demo(*args):
    # The offline client must ignore any live settings inherited from the shell.
    env = {**os.environ, "PYTHONUTF8": "1", "GIT_MCP_REPO": "invalid/repo/name"}
    env.pop("GIT_MCP_TOKEN", None)
    return subprocess.run(
        [sys.executable, "-m", "git_mcp.demo", *args],
        env=env, capture_output=True, encoding="utf-8", timeout=45,
    )


class DemoTests(unittest.TestCase):
    def test_review_from_change_map_to_prompt_over_stdio(self):
        result = run_demo("--review")
        self.assertEqual(result.returncode, 0, result.stderr)
        output = result.stdout
        self.assertIn("Offline demo (fictional repository)", output)
        self.assertIn("src/loans.py -> src/returns.py", output)
        self.assertIn("--- aaaaaaa/tests/test_loans.py", output)
        self.assertIn("+++ ddddddd/tests/test_loans.py", output)
        self.assertIn("-from src.loans import is_overdue", output)
        self.assertIn("+from src.returns import is_overdue", output)
        self.assertIn("assert not is_overdue(3, 3)", output)
        self.assertIn("ddddddd Rename the loans module and update its test", output)
        self.assertNotIn("Fix overdue counts", output)
        self.assertIn("#11 Show the due date", output)
        self.assertEqual(output.count("#12 Add renewal reminders [draft]"), 1)
        self.assertIn("#9 Cover returns at midnight [open]", output)

    def test_review_rejects_conflicting_flags_before_starting_a_server(self):
        for flags in (["--live"], ["--ref", "main"], ["--preview", "README.md"],
                      ["--since", "2026-03-03T00:00:00Z"], ["--triage"], ["--compare", "a", "b"]):
            with self.subTest(flags=flags), patch.object(sys, "argv", ["demo", "--review", *flags]):
                with patch.object(demo, "walkthrough") as run, redirect_stderr(io.StringIO()):
                    with self.assertRaises(SystemExit) as error:
                        demo.main()
                    self.assertEqual(error.exception.code, 2)
                    run.assert_not_called()

    def test_standup_keeps_open_work_on_a_failed_commit_lookup(self):
        result = run_demo("--standup", "--ref", "missing")
        self.assertEqual(result.returncode, 1)
        self.assertIn("Commits in the window · unavailable", result.stdout)
        self.assertIn("Currently open issues · ok", result.stdout)
        self.assertIn("#12 Add renewal reminders [draft]", result.stdout)


class ReviewFailureTests(unittest.IsolatedAsyncioTestCase):
    async def test_refuse_live_access_even_when_calling_the_client_directly(self):
        with self.assertRaisesRegex(ValueError, "offline"):
            await demo.walkthrough(live=True, review=True)

    async def test_incomplete_or_wrong_revision_stops_before_printing_a_diff(self):
        async with connect(demo=True) as github:
            change = (await compare_refs(github, "main", "review")).model_dump()
        # Simulate a base branch that moved past the common ancestor.
        change["base_sha"] = "e" * 40
        target = {"path": "tests/test_loans.py", "ref": change["merge_base_sha"]}
        for mismatch in ({"truncated": True}, {"commit_sha": change["base_sha"]}, {"path": "other.py"}):
            with self.subTest(mismatch=mismatch):
                preview = {"commit_sha": target["ref"], "path": target["path"],
                           "text": "incomplete data", "truncated": False, **mismatch}
                session = AsyncMock()
                session.call_tool.side_effect = [
                    CallToolResult(content=[], structuredContent=value) for value in (change, preview)
                ]
                with redirect_stdout(io.StringIO()) as output, redirect_stderr(io.StringIO()) as error:
                    self.assertEqual(await demo.show_review(session), 1)
                session.call_tool.assert_awaited_with("preview_file", target)
                session.get_prompt.assert_not_called()
                self.assertIn("incomplete or mismatched", error.getvalue())
                self.assertNotIn("incomplete data", output.getvalue())
