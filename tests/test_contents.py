"""Verify snapshot consistency and content limits without reaching GitHub."""

import base64
import unittest

import httpx

from git_mcp.contents import MAX_FILE_BYTES, list_directory, preview_file
from git_mcp.github import GitHubError, connect

COMMIT, ROOT, BLOB = "1" * 40, "2" * 40, "3" * 40


class Snapshot:
    """Mock a branch that moves immediately after the first resolution."""

    def __init__(self, raw=b"hello"):
        self.requests = []
        self.item = {
            "path": "notes.txt", "type": "blob", "mode": "100644",
            "sha": BLOB, "size": len(raw),
        }
        self.tree = {"sha": ROOT, "tree": [self.item], "truncated": False}
        self.blob = {
            "sha": BLOB, "encoding": "base64", "size": len(raw),
            "content": base64.encodebytes(raw).decode(),
        }

    def __call__(self, request):
        self.requests.append(request)
        if request.method != "GET" or request.url.host != "api.github.com":
            raise AssertionError("Unexpected request")
        path = request.url.path.removeprefix("/repos/team/project")
        if path == "/commits":
            head = COMMIT if len(self.requests) == 1 else "4" * 40
            return httpx.Response(200, json=[{"sha": head, "commit": {"tree": {"sha": ROOT}}}])
        if path == "/git/trees/" + ROOT:
            return httpx.Response(200, json=self.tree)
        if path == "/git/blobs/" + BLOB:
            return httpx.Response(200, json=self.blob)
        raise AssertionError(f"Unexpected path {path}")

    def open(self):
        return connect("team/project", transport=httpx.MockTransport(self))


class BrowseTests(unittest.IsolatedAsyncioTestCase):
    async def test_nested_path_and_two_revisions(self):
        async with connect(demo=True) as gh:
            folder = await list_directory(gh, "src", ref="main")
            current = await preview_file(gh, "src/loans.py", ref=folder.commit_sha)
            older = await preview_file(gh, "src/loans.py", ref="before-fix")
        self.assertEqual([e.path for e in folder.entries], ["src/loans.py"])
        self.assertEqual(folder.entries[0].sha, current.sha)
        self.assertNotEqual(current.sha, older.sha)
        self.assertEqual(older.commit_sha, "b" * 40)
        self.assertIn("due < today", current.text)
        self.assertIn("due <= today", older.text)
        self.assertTrue(current.url.endswith(f"/blob/{folder.commit_sha}/src/loans.py"))
        self.assertTrue(folder.url.endswith(f"/tree/{folder.commit_sha}/src"))
        self.assertFalse(current.truncated)

    async def test_root_lists_directories_first_and_resumes(self):
        async with connect(demo=True) as gh:
            first = await list_directory(gh, limit=2)
            rest = await list_directory(gh, ref=first.commit_sha, limit=2, offset=first.next_offset)
        self.assertEqual([e.path for e in first.entries], ["src", "tests"])
        self.assertTrue(first.truncated)
        self.assertFalse(first.github_truncated)
        self.assertEqual(first.next_offset, 2)
        self.assertEqual(first.sha, rest.sha)
        self.assertEqual(rest.entries[0].path, "README.md")
        self.assertIsNone(rest.next_offset)
        self.assertFalse(rest.truncated)

    async def test_branch_is_resolved_once_and_paths_stay_out_of_api_urls(self):
        fixture = Snapshot("தமிழ் 📚\n".encode())
        fixture.item["path"] = "unit #1?.txt"
        async with fixture.open() as gh:
            result = await preview_file(gh, "unit #1?.txt", ref="feature/a&b", max_chars=5)
        self.assertEqual(result.text, "தமிழ்")
        self.assertTrue(result.truncated)
        self.assertEqual(result.sha, BLOB)
        self.assertEqual(result.url, f"https://github.com/team/project/blob/{COMMIT}/unit%20%231%3F.txt")
        self.assertEqual(len(fixture.requests), 3)
        self.assertEqual(dict(fixture.requests[0].url.params), {
            "sha": "feature/a&b", "per_page": "1", "page": "1"
        })
        self.assertFalse(any(req.url.query for req in fixture.requests[1:]))

    async def test_missing_paths_wrong_kinds_and_unknown_ref(self):
        async with connect(demo=True) as gh:
            with self.assertRaisesRegex(GitHubError, "Path not found"):
                await preview_file(gh, "src/missing.py")
            with self.assertRaisesRegex(GitHubError, "Path not found"):
                await list_directory(gh, "Src")
            with self.assertRaisesRegex(GitHubError, "directory"):
                await list_directory(gh, "README.md")
            with self.assertRaisesRegex(GitHubError, "regular files"):
                await preview_file(gh, "src")
            with self.assertRaisesRegex(GitHubError, "ref"):
                await list_directory(gh, ref="missing")

    async def test_unsafe_paths_are_rejected_before_api_calls(self):
        fixture = Snapshot()
        async with fixture.open() as gh:
            for path in (
                "../private", "./readme", "a/../b", "/absolute", "a//b", "a/", "a\\b",
                "C:/secret", "%2E%2E/x", "a%2fb", "a\x00b", "a\nb", "a/" * 16 + "b", "a" * 1025,
            ):
                for tool in (preview_file, list_directory):
                    with self.subTest(path=path, tool=tool.__name__), self.assertRaises(GitHubError):
                        await tool(gh, path)
            with self.assertRaises(GitHubError):
                await preview_file(gh, "")
        self.assertEqual(fixture.requests, [])

    async def test_symlinks_and_submodules_are_listed_but_never_followed(self):
        for mode, obj_type, kind in (("120000", "blob", "symlink"), ("160000", "commit", "submodule")):
            fixture = Snapshot()
            fixture.item.update(mode=mode, type=obj_type)
            async with fixture.open() as gh:
                self.assertEqual((await list_directory(gh)).entries[0].kind, kind)
                with self.assertRaisesRegex(GitHubError, "regular files"):
                    await preview_file(gh, "notes.txt")
                with self.assertRaisesRegex(GitHubError, "directory"):
                    await preview_file(gh, "notes.txt/test")
            self.assertFalse(any("/blobs/" in r.url.path for r in fixture.requests))

    async def test_oversized_file_rejected_before_blob_download(self):
        fixture = Snapshot()
        fixture.item["size"] = MAX_FILE_BYTES + 1
        async with fixture.open() as gh:
            with self.assertRaisesRegex(GitHubError, "256 KiB"):
                await preview_file(gh, "notes.txt")
        self.assertEqual(len(fixture.requests), 2)

    async def test_empty_exact_length_and_maximum_size(self):
        for size in (0, 3, MAX_FILE_BYTES):
            async with Snapshot(b"a" * size).open() as gh:
                file = await preview_file(gh, "notes.txt", max_chars=3)
                self.assertEqual(file.truncated, size > 3)
                self.assertEqual(file.text, "a" * min(size, 3))
                self.assertEqual(file.size_bytes, size)

    async def test_binary_content_rejected_even_after_preview_cutoff(self):
        for raw in (b"\x89PNG", b"hello\x00", b"start\x1b[2J", b"\xff\xfe"):
            async with Snapshot(raw).open() as gh:
                with self.assertRaisesRegex(GitHubError, "Binary"):
                    await preview_file(gh, "notes.txt", max_chars=1)

    async def test_unknown_entries_in_partial_tree_are_not_reported_missing(self):
        fixture = Snapshot()
        fixture.tree["truncated"] = True
        async with fixture.open() as gh:
            listing = await list_directory(gh)
            self.assertTrue(listing.github_truncated)
            self.assertTrue(listing.truncated)
            self.assertIsNone(listing.next_offset)
            with self.assertRaisesRegex(GitHubError, "partial tree"):
                await preview_file(gh, "another.txt")

    async def test_invalid_blob_or_tree_is_not_forwarded(self):
        for bad in ({"content": "!!!!@@@@", "size": 5}, {"size": 6}, {"encoding": "raw"},
                    {"sha": "f" * 40}, {"content": "YWFhYQ=="}):
            fixture = Snapshot()
            fixture.blob.update(bad)
            async with fixture.open() as gh:
                with self.assertRaises(GitHubError):
                    await preview_file(gh, "notes.txt")
        fixture = Snapshot()
        fixture.item["sha"] = "../secret"
        async with fixture.open() as gh:
            with self.assertRaisesRegex(GitHubError, "invalid directory"):
                await preview_file(gh, "notes.txt")
        self.assertEqual(len(fixture.requests), 2)
