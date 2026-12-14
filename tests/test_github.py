"""Exercise the GitHub REST adapter without a network or a real token."""

import unittest

import httpx

from git_mcp.github import GitHubError, connect, validate_repository


class GitHubTests(unittest.IsolatedAsyncioTestCase):
    def test_repository_is_a_name_not_a_url_or_path(self):
        self.assertEqual(validate_repository("Team-2/.github"), "Team-2/.github")
        for name in ("https://example.org/a/b", "a/b?c", "../b", "a/..", "a/.", "a/b/c", ""):
            with self.subTest(name=name), self.assertRaises(ValueError):
                validate_repository(name)

    async def test_overview_filters_private_fields(self):
        def handler(request):
            self.assertEqual(request.method, "GET")
            self.assertEqual(str(request.url), "https://api.github.com/repos/team/project")
            self.assertEqual(request.headers["authorization"], "Bearer fake-token")
            self.assertEqual(request.headers["x-github-api-version"], "2026-03-10")
            return httpx.Response(200, json={
                "visibility": "private", "default_branch": "trunk",
                "stargazers_count": 1, "forks_count": 2, "description": None,
                "permissions": {"admin": True},
            })

        async with connect("team/project", "fake-token", transport=httpx.MockTransport(handler)) as gh:
            result = await gh.overview()
        self.assertEqual(result.default_branch, "trunk")
        self.assertIsNone(result.language)
        self.assertEqual(result.source, "github")
        self.assertNotIn("permissions", result.model_dump())

    async def test_branch_query_encoding_author_fallback_and_subject(self):
        def handler(request):
            self.assertEqual(request.url.path, "/repos/team/project/commits")
            self.assertNotIn("authorization", request.headers)
            self.assertEqual(dict(request.url.params), {
                "sha": "feat/a&b", "page": "2", "per_page": "1"
            })
            return httpx.Response(200, json=[{
                "sha": "d" * 40, "author": None,
                "commit": {
                    "author": {"name": "Dev", "email": "private@example.org"},
                    "committer": {"date": "2026-03-01T12:00:00Z"},
                    "message": "Include due dates\n\nDetails stay on GitHub.",
                },
            }], headers={"Link": '<https://example.org/ignore>; rel="next"'})

        async with connect("team/project", transport=httpx.MockTransport(handler)) as gh:
            result = await gh.recent_commits("feat/a&b", 1, 2)
        self.assertEqual(result.next_page, 3)
        self.assertEqual(result.commits[0].subject, "Include due dates")
        self.assertIsNone(result.commits[0].message)
        self.assertNotIn("Details stay on GitHub.", result.model_dump_json())
        self.assertEqual(result.commits[0].author, "Dev")
        self.assertEqual(result.commits[0].url, "https://github.com/team/project/commit/" + "d" * 40)
        self.assertNotIn("private@example.org", result.model_dump_json())

    async def test_demo_ignores_real_settings_and_paginates(self):
        async with connect("invalid", "bad token", demo=True) as gh:
            self.assertEqual((await gh.overview()).source, "demo")
            first = await gh.recent_commits("main", 2, 1)
            last = await gh.recent_commits("main", 2, first.next_page)
        self.assertEqual(len(first.commits), 2)
        self.assertEqual(len(last.commits), 1)
        self.assertIsNone(last.next_page)
        self.assertNotEqual(first.commits[0].sha, last.commits[0].sha)

    async def test_empty_repository_has_no_history(self):
        def empty(request):
            return httpx.Response(409, json={"message": "Git Repository is empty."})

        async with connect(transport=httpx.MockTransport(empty)) as gh:
            result = await gh.recent_commits(None, 5, 1)
        self.assertEqual(result.commits, [])
        self.assertIsNone(result.next_page)

    async def test_errors_do_not_echo_credentials_or_response_bodies(self):
        cases = [
            (401, {}, "token"),
            (403, {}, "permissions"),
            (403, {"X-RateLimit-Remaining": "0"}, "rate limit"),
            (403, {"Retry-After": "30"}, "rate limit"),
            (404, {}, "not found"),
            (409, {}, "HTTP 409"),
            (422, {}, "ref"),
            (429, {}, "rate limit"),
            (503, {}, "HTTP 503"),
        ]
        for status, headers, message in cases:
            with self.subTest(status=status):
                def handler(request):
                    return httpx.Response(status, headers=headers, text="private upstream data")

                async with connect(token="fake-secret", transport=httpx.MockTransport(handler)) as gh:
                    with self.assertRaisesRegex(GitHubError, message) as error:
                        await gh.recent_commits(None, 1, 1)
                self.assertNotIn("private upstream data", str(error.exception))
                self.assertNotIn("fake-secret", str(error.exception))

    async def test_redirect_stays_on_github(self):
        calls = []

        def redirect(request):
            calls.append(request.url.host)
            return httpx.Response(301, headers={"Location": "https://example.org/other"})

        async with connect(transport=httpx.MockTransport(redirect)) as gh:
            with self.assertRaisesRegex(GitHubError, "moved"):
                await gh.overview()
        self.assertEqual(calls, ["api.github.com"])

    async def test_timeout_is_actionable(self):
        def timeout(request):
            raise httpx.ReadTimeout("private request details")

        async with connect(transport=httpx.MockTransport(timeout)) as gh:
            with self.assertRaisesRegex(GitHubError, "timed out"):
                await gh.overview()

    async def test_unexpected_data_is_not_a_valid_empty_result(self):
        for value in ({"message": "private response"}, [{"sha": "x", "commit": {}}], None):
            with self.subTest(value=value):
                def malformed(request):
                    return httpx.Response(200, json=value)

                async with connect(transport=httpx.MockTransport(malformed)) as gh:
                    with self.assertRaisesRegex(GitHubError, "invalid commit data"):
                        await gh.recent_commits(None, 1, 1)
                    with self.assertRaisesRegex(GitHubError, "invalid repository data"):
                        await gh.overview()
