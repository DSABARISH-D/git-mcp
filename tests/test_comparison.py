"""Compare pinned revisions through the real GitHub adapter with offline responses."""

import unittest

import httpx

from git_mcp.comparison import compare_refs, likely_test
from git_mcp.contents import preview_file
from git_mcp.github import GitHubError, connect

BASE = "1" * 40
HEAD = "2" * 40
ANCESTOR = "3" * 40


def change(path, **fields):
    return {"filename": path, "status": "modified", "additions": 2, "deletions": 1, **fields}


def response(**overrides):
    return {
        "base_commit": {"sha": BASE},
        "merge_base_commit": {"sha": ANCESTOR},
        "status": "diverged", "ahead_by": 3, "behind_by": 1, "files": [],
        **overrides,
    }


class ComparisonTests(unittest.IsolatedAsyncioTestCase):
    async def compare(self, payload, *, http_status=200):
        def handler(request):
            self.assertEqual(request.method, "GET")
            self.assertEqual(request.url.host, "api.github.com")
            if request.url.path == "/repos/team/project/commits":
                sha = {"main": BASE, "feature/a&b": HEAD}[request.url.params["sha"]]
                return httpx.Response(200, json=[{"sha": sha, "commit": {"tree": {"sha": "f" * 40}}}])
            self.assertEqual(request.url.path, f"/repos/team/project/compare/{BASE}...{HEAD}")
            self.assertEqual(dict(request.url.params), {"page": "1", "per_page": "1"})
            # More commit pages do not imply more pages of changed files.
            return httpx.Response(
                http_status, json=payload, headers={"Link": '<https://example.org/>; rel="next"'}
            )

        async with connect("team/project", transport=httpx.MockTransport(handler)) as github:
            return await compare_refs(github, "main", "feature/a&b")

    async def test_directory_totals_and_rename_across_directories(self):
        rows = [
            change("src/old.py", status="removed", additions=0, deletions=7),
            change("src/lib/calc.py", status="renamed", previous_filename="old/calc.py"),
            change("README.md", patch="private patch", blob_url="https://example.org/ignore"),
            change("src/lib/calc.test.ts", status="added", additions=4, deletions=0),
        ]
        result = await self.compare(response(files=rows))
        self.assertEqual(result.merge_base_sha, ANCESTOR)
        self.assertEqual(result.url, f"https://github.com/team/project/compare/{BASE}...{HEAD}")
        self.assertEqual((result.status, result.ahead_by, result.behind_by), ("diverged", 3, 1))
        self.assertFalse(result.partial)
        self.assertEqual(result.partial_reasons, [])
        self.assertEqual([group.directory for group in result.directories], [".", "src", "src/lib"])
        self.assertEqual(result.totals.model_dump(), {
            "file_count": 4, "additions": 8, "deletions": 9, "renames": 1, "likely_tests": 1,
        })
        library = result.directories[-1]
        self.assertEqual((library.totals.additions, library.totals.deletions), (6, 1))
        self.assertEqual(library.files[0].previous_path, "old/calc.py")
        self.assertTrue(library.files[1].likely_test)
        self.assertNotIn("private patch", result.model_dump_json())
        self.assertNotIn("example.org", result.model_dump_json())

    async def test_identical_ref_resolves_once_even_if_branch_moves(self):
        calls = []

        def moving(request):
            calls.append(request.url.path)
            sha = BASE if len(calls) == 1 else HEAD
            return httpx.Response(200, json=[{"sha": sha, "commit": {"tree": {"sha": "f" * 40}}}])

        async with connect("team/project", transport=httpx.MockTransport(moving)) as github:
            result = await compare_refs(github, "main", "main")
        self.assertEqual(calls, ["/repos/team/project/commits"])
        self.assertEqual(result.status, "identical")
        self.assertEqual(result.base_sha, result.head_sha)
        self.assertFalse(result.partial)
        self.assertEqual(result.totals.file_count, 0)
        self.assertEqual(result.directories, [])

    async def test_unknown_ref_cannot_compare_equal_to_itself(self):
        async with connect(demo=True) as github:
            with self.assertRaisesRegex(GitHubError, "ref"):
                await compare_refs(github, "missing", "missing")

    async def test_demo_renamed_file_and_import_match_the_pinned_snapshots(self):
        async with connect(demo=True) as github:
            result = await compare_refs(github, "main", "review")
            rename = result.directories[0].files[0]
            before = await preview_file(github, rename.previous_path, result.base_sha)
            after = await preview_file(github, rename.path, result.head_sha)
            test = await preview_file(github, "tests/test_loans.py", result.head_sha)
            reverse = await compare_refs(github, "review", "main")
        self.assertEqual(before.sha, after.sha)
        self.assertIn("from src.returns import", test.text)
        self.assertEqual(result.totals.renames, 1)
        self.assertEqual((reverse.status, reverse.behind_by), ("behind", 1))
        self.assertEqual(reverse.merge_base_sha, reverse.head_sha)
        self.assertEqual(reverse.totals.file_count, 0)

    async def test_github_file_limit_is_visible_even_at_exactly_300(self):
        rows = [change(f"src/{i}.py") for i in range(300)]
        below = await self.compare(response(files=rows[:-1]))
        at_limit = await self.compare(response(files=rows))
        self.assertFalse(below.partial)
        self.assertTrue(at_limit.partial)
        self.assertIn("300", at_limit.partial_reasons[0])
        self.assertEqual(at_limit.totals.file_count, 300)
        self.assertEqual(at_limit.totals.additions, 600)

    async def test_missing_file_list_and_truncation_are_disclosed(self):
        missing = response()
        del missing["files"]
        for payload in (missing, response(truncated=True), response(too_large=True)):
            with self.subTest(payload=payload):
                result = await self.compare(payload)
                self.assertTrue(result.partial)
                self.assertTrue(result.partial_reasons)

    async def test_missing_counts_are_unknown_and_other_sums_survive(self):
        rows = [change("src/logo.bin", additions=None), change("docs/file.md", status="renamed")]
        result = await self.compare(response(files=rows))
        self.assertTrue(result.partial)
        self.assertEqual(len(result.partial_reasons), 2)
        self.assertIsNone(result.totals.additions)
        self.assertEqual(result.totals.deletions, 2)
        self.assertEqual(result.directories[0].totals.additions, 2)
        self.assertEqual(result.totals.renames, 1)

    async def test_invalid_data_and_permission_errors_are_redacted(self):
        for payload in (
            {"message": "private body"}, response(base_commit={"sha": HEAD}),
            response(files={}), response(files=[None]), response(files=[change("x", additions=-1)]),
            response(merge_base_commit={"sha": "../x"}), response(ahead_by=False),
        ):
            with self.subTest(payload=payload), self.assertRaisesRegex(GitHubError, "invalid comparison"):
                await self.compare(payload)
        with self.assertRaisesRegex(GitHubError, "denied") as error:
            await self.compare({"message": "private body"}, http_status=403)
        self.assertNotIn("private body", str(error.exception))

    def test_documented_likely_test_rules(self):
        for path in (
            "tests/fixtures/a.json", "test/app.py", "ui/__tests__/x.ts", "Spec/cart.rb",
            "specs/main.cs", "test_cart.py", "cart_test.go", "a.test.tsx", "b.spec.js",
            "java/CartTest.java", "CartTests.kt",
        ):
            with self.subTest(path=path):
                self.assertTrue(likely_test(path))
        for path in ("contest/a.py", "src/testing/config.py", "Contest.java", "testimony.md", "app.ts"):
            with self.subTest(path=path):
                self.assertFalse(likely_test(path))
