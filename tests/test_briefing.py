"""Exercise the briefing with deterministic demo data and simulated GitHub responses."""

import unittest
from datetime import UTC, datetime, timedelta

import httpx

from git_mcp.briefing import project_briefing
from git_mcp.github import connect


NEXT = {"Link": '<https://example.org/ignored>; rel="next"'}


def commit(letter, date):
    return {"sha": letter * 40, "commit": {"message": "Change a file", "committer": {"date": date}}}


def issue(number):
    return {
        "number": number, "state": "open", "title": "Check the deadline",
        "updated_at": "2026-03-10T12:00:00Z", "labels": [],
    }


class BriefingTests(unittest.IsolatedAsyncioTestCase):
    async def test_demo_defaults_include_links_and_keep_drafts_separate(self):
        async with connect(demo=True) as github:
            result = await project_briefing(github)
        self.assertEqual(result.source, "demo")
        self.assertEqual(result.until, datetime(2026, 3, 5, 12, tzinfo=UTC))
        self.assertEqual(result.until - result.since, timedelta(hours=48))
        self.assertEqual([row.sha for row in result.commits.items], ["a" * 40, "b" * 40])
        self.assertEqual([row.number for row in result.issues.items], [11, 7])
        self.assertEqual([row.draft for row in result.pull_requests.items], [True, False])
        root = "https://github.com/demo-owner/campus-library"
        self.assertEqual(result.commits.items[0].url, f"{root}/commit/" + "a" * 40)
        self.assertEqual(result.issues.items[0].url, f"{root}/issues/11")
        self.assertEqual(result.pull_requests.items[0].url, f"{root}/pull/12")
        for section in (result.commits, result.issues, result.pull_requests):
            self.assertEqual(section.status, "ok")
            self.assertIsNone(section.note)

    async def test_window_converts_to_utc_and_applies_only_to_commits(self):
        def respond(request):
            params = request.url.params
            if request.url.path.endswith("/commits"):
                self.assertEqual(params["sha"], "feature/loans")
                self.assertEqual(params["since"], "2026-03-03T23:59:59Z")
                self.assertEqual(params["until"], "2026-03-05T00:00:00Z")
                return httpx.Response(200, json=[
                    commit("a", "2026-03-05T00:00:00Z"),
                    commit("b", "2026-03-04T23:59:59Z"),
                    commit("c", "2026-03-04T05:30:00+05:30"),
                    commit("d", "2026-03-03T23:59:59Z"),
                ])
            self.assertTrue({"since", "until", "sha"}.isdisjoint(params))
            self.assertEqual(params["state"], "open")
            return httpx.Response(200, json=[issue(7)] if request.url.path.endswith("/issues") else [])

        async with connect(transport=httpx.MockTransport(respond)) as github:
            result = await project_briefing(
                github, "2026-03-04T05:30:00+05:30", "2026-03-05T05:30:00+05:30", "feature/loans"
            )
        self.assertEqual(result.since, datetime(2026, 3, 4, tzinfo=UTC))
        self.assertEqual([row.sha for row in result.commits.items], ["b" * 40, "c" * 40])
        self.assertEqual(result.issues.items[0].number, 7)
        self.assertEqual(result.pull_requests.status, "empty")

    async def test_invalid_windows_fail_before_requests(self):
        def unexpected(request):
            self.fail("Invalid window reached GitHub")

        end = "2026-03-04T00:00:00Z"
        async with connect(transport=httpx.MockTransport(unexpected)) as github:
            for start in (
                "invalid", "2026-03-03T00:00:00", "2026-03-03T00:00:00.0000009Z",
                "2026-03-03T10:00:00+02:99", "1969-12-31T23:59:59Z", end, "2026-03-05T00:00:00Z",
            ):
                with self.subTest(start=start), self.assertRaises(ValueError):
                    await project_briefing(github, since=start, until=end)

    async def test_no_commits_and_unavailable_commits_are_different(self):
        async with connect(demo=True) as github:
            empty = await project_briefing(github, since="2026-03-05T00:00:00Z")
            missing = await project_briefing(github, ref="missing")
        self.assertEqual(empty.commits.status, "empty")
        self.assertIsNone(empty.commits.note)
        self.assertEqual(missing.commits.status, "unavailable")
        self.assertIn("ref", missing.commits.note)
        self.assertEqual(missing.issues, empty.issues)
        self.assertEqual(missing.pull_requests, empty.pull_requests)

    async def test_limited_results_are_marked_partial_per_source(self):
        async with connect(demo=True) as github:
            result = await project_briefing(github, since="2026-03-05T00:00:00Z", ref="review", limit=1)
        self.assertEqual(result.commits.status, "ok")
        self.assertEqual(result.commits.items[0].sha, "d" * 40)
        for section in (result.issues, result.pull_requests):
            self.assertEqual(section.status, "partial")
            self.assertEqual(len(section.items), 1)
            self.assertTrue(section.note)

    async def test_mixed_issue_pages_and_independent_failures(self):
        def respond(request):
            self.assertEqual(request.url.host, "api.github.com")
            if request.url.path.endswith("/pulls"):
                return httpx.Response(403, text="private response")
            if request.url.path.endswith("/commits"):
                return httpx.Response(200, json=[])
            page = request.url.params["page"]
            if page == "1":
                return httpx.Response(200, headers=NEXT, json=[{"pull_request": {}}])
            if page == "2":
                return httpx.Response(200, headers=NEXT, json=[issue(7)])
            return httpx.Response(503, text="private response")

        async with connect(transport=httpx.MockTransport(respond)) as github:
            result = await project_briefing(github)
        self.assertEqual(result.commits.status, "empty")
        self.assertEqual(result.pull_requests.status, "unavailable")
        self.assertEqual(result.issues.status, "partial")
        self.assertEqual([row.number for row in result.issues.items], [7])
        self.assertIn("503", result.issues.note)
        self.assertNotIn("private response", result.model_dump_json())

    async def test_page_budget_and_unknown_dates_cannot_prove_an_empty_result(self):
        pages = []

        def respond(request):
            if request.url.path.endswith("/issues"):
                pages.append(request.url.params["page"])
                return httpx.Response(200, headers=NEXT, json=[{"pull_request": {}}])
            if request.url.path.endswith("/commits"):
                return httpx.Response(200, json=[commit("a", None), commit("b", "2026-03-03T00:00:00")])
            return httpx.Response(200, json=[issue(8), issue(8)])

        async with connect(transport=httpx.MockTransport(respond)) as github:
            result = await project_briefing(github)
        self.assertEqual(pages, ["1", "2", "3"])
        for section in (result.issues, result.commits):
            self.assertEqual(section.status, "partial")
            self.assertEqual(section.items, [])
            self.assertTrue(section.note)
        self.assertEqual([row.number for row in result.pull_requests.items], [8])
        self.assertIsNone(result.pull_requests.items[0].draft)
