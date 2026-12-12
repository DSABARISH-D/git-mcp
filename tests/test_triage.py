"""Exercise both read-only triage endpoints with GitHub-shaped pages."""

import unittest

import httpx

from git_mcp.github import GitHubError, connect


def issue(**changes):
    return {
        "number": 4, "state": "open", "title": "Renewal receipt",
        "labels": [{"name": "bug", "color": "ff0000"}, "receipts"],
        "updated_at": "2026-03-05T12:00:00Z",
        "body": "private body", "html_url": "https://example.org/wrong",
        **changes,
    }


class TriageTests(unittest.IsolatedAsyncioTestCase):
    async def test_mixed_issues_page_filters_pr_and_preserves_pagination(self):
        def handler(request):
            self.assertEqual(request.method, "GET")
            self.assertEqual(request.url.host, "api.github.com")
            self.assertEqual(request.url.path, "/repos/team/project/issues")
            self.assertEqual(dict(request.url.params), {
                "state": "open", "sort": "updated", "direction": "desc",
                "per_page": "3", "page": "2",
            })
            return httpx.Response(200, json=[
                issue(number=6, pull_request={}), issue(number=5, state="closed"), issue(),
            ], headers={"Link": '<https://example.org/untrusted>; rel="next"'})

        async with connect("team/project", transport=httpx.MockTransport(handler)) as gh:
            page = await gh.list_open_issues(3, 2)
        self.assertEqual((page.repository, page.source, page.page, page.next_page),
                         ("team/project", "github", 2, 3))
        self.assertEqual([i.number for i in page.issues], [4])
        self.assertEqual(page.issues[0].model_dump(mode="json"), {
            "number": 4, "title": "Renewal receipt", "labels": ["bug", "receipts"],
            "updated_at": "2026-03-05T12:00:00Z", "url": "https://github.com/team/project/issues/4",
        })

    async def test_pulls_keep_true_false_and_unspecified_draft_status(self):
        def handler(request):
            self.assertEqual(request.method, "GET")
            self.assertEqual(request.url.path, "/repos/team/project/pulls")
            self.assertEqual(dict(request.url.params), {
                "state": "open", "sort": "updated", "direction": "desc", "per_page": "4", "page": "1",
            })
            return httpx.Response(200, json=[
                issue(number=8, draft=True), issue(number=7, draft=False), issue(number=6),
                issue(number=5, state="closed", draft=False),
            ])

        async with connect("team/project", transport=httpx.MockTransport(handler)) as gh:
            page = await gh.list_open_pull_requests(4, 1)
        self.assertIsNone(page.next_page)
        self.assertEqual([p.draft for p in page.pull_requests], [True, False, None])
        self.assertEqual(page.pull_requests[0].url, "https://github.com/team/project/pull/8")
        self.assertNotIn("private body", page.model_dump_json())

    async def test_pr_only_first_page_does_not_hide_later_issues(self):
        async with connect(demo=True) as gh:
            page = await gh.list_open_issues(1, 1)
            self.assertEqual(page.issues, [])
            self.assertEqual(page.next_page, 2)
            issues = []
            while page.next_page is not None:
                page = await gh.list_open_issues(1, page.next_page)
                issues.extend(i.number for i in page.issues)
            first = await gh.list_open_pull_requests(1, 1)
            last = await gh.list_open_pull_requests(1, first.next_page)
        pulls = [p.number for p in first.pull_requests + last.pull_requests]
        self.assertEqual(issues, [11, 7])
        self.assertEqual(pulls, [12, 9])
        self.assertTrue(set(issues).isdisjoint(pulls))
        self.assertIsNone(last.next_page)

    async def test_empty_repository_work_lists(self):
        transport = httpx.MockTransport(lambda _: httpx.Response(200, json=[]))
        async with connect(transport=transport) as gh:
            issues = await gh.list_open_issues(5, 1)
            pulls = await gh.list_open_pull_requests(5, 1)
        self.assertEqual((issues.issues, issues.next_page), ([], None))
        self.assertEqual((pulls.pull_requests, pulls.next_page), ([], None))

    async def test_malformed_upstream_results_return_a_redacted_error(self):
        for payload in (
            {"message": "private body"}, [None], [issue(number=False)],
            [issue(labels="private body")], [issue(labels=[{"color": "red"}])],
            [issue(updated_at="2026-03-05T12:00:00")],
        ):
            with self.subTest(payload=payload):
                transport = httpx.MockTransport(lambda _: httpx.Response(200, json=payload))
                async with connect(transport=transport) as gh:
                    for tool in (gh.list_open_issues, gh.list_open_pull_requests):
                        with self.assertRaisesRegex(GitHubError, "invalid") as error:
                            await tool(5, 1)
                        self.assertNotIn("private body", str(error.exception))

    async def test_bad_draft_flag_and_rate_limit_return_errors(self):
        transport = httpx.MockTransport(lambda _: httpx.Response(200, json=[issue(draft="false")]))
        async with connect(transport=transport) as gh:
            with self.assertRaisesRegex(GitHubError, "invalid pull request"):
                await gh.list_open_pull_requests(5, 1)
        transport = httpx.MockTransport(lambda _: httpx.Response(403, headers={"Retry-After": "5"}))
        async with connect(transport=transport) as gh:
            with self.assertRaisesRegex(GitHubError, "rate limit"):
                await gh.list_open_issues(5, 1)
