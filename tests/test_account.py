"""Public account reporting, isolated from credentials and other chat scopes."""

import unittest
from datetime import datetime, timezone

import httpx

from git_mcp.account import report, window
from git_mcp.chat import create_app
from git_mcp.github import GitHubError, PUBLIC_ACCOUNT, connect
from git_mcp.questions import Question, account_route
from git_mcp.server import create_server

BASE = "https://chat.example.org"
STAMP = "2026-12-14T02:21:00Z"
WHO = PUBLIC_ACCOUNT


def project(name, number, language="Python", **changes):
    return {
        "id": number, "name": name, "full_name": f"{WHO}/{name}", "private": False,
        "fork": False, "language": language, "stargazers_count": number, "pushed_at": STAMP, **changes,
    }


def event(number, name, **changes):
    return {
        "id": str(number), "type": "PushEvent", "public": True, "actor": {"login": WHO},
        "repo": {"name": name}, "payload": {"ref": "refs/heads/dev", "head": "a" * 40},
        "created_at": STAMP, **changes,
    }


def commit(name, number):
    return {
        "sha": "b" * 40, "author": {"login": WHO}, "repository": project(name, number),
        "commit": {"author": {"name": WHO, "date": STAMP}, "committer": {"date": STAMP},
                   "message": "Fix auth\n\nKeep <code> as text."},
    }


def public(handler, **options):
    app = create_app(public_hosts=frozenset({"chat.example.org"}), transport=httpx.MockTransport(handler), **options)
    return httpx.AsyncClient(base_url=BASE, transport=httpx.ASGITransport(app=app), headers={"Origin": BASE})


class AccountTests(unittest.IsolatedAsyncioTestCase):
    async def test_default_chat_aggregates_three_sources_without_using_private_data(self):
        calls = []

        def handler(request):
            self.assertNotIn("authorization", request.headers)
            self.assertEqual(request.method, "GET")
            self.assertEqual(request.url.host, "api.github.com")
            calls.append(request.url.path)
            if request.url.path == f"/users/{WHO}/repos":
                return httpx.Response(200, json=[project("one", 1), project("two", 2, "Java"),
                                                project("secret", 3, private=True)])
            if request.url.path == f"/users/{WHO}/events/public":
                return httpx.Response(200, json=[
                    event(1, f"{WHO}/one"), event(2, "community/project"),
                    event(3, f"{WHO}/secret", public=False), event(4, "other/secret", actor={"login": "other"}),
                ])
            self.assertEqual(request.url.path, "/search/commits")
            self.assertEqual(request.url.params["q"], "author:" + WHO)
            return httpx.Response(200, json={"total_count": 2, "items": [commit("one", 1), commit("two", 2)]})

        async with public(handler) as chat:
            self.assertEqual((await chat.get("/config")).json()["account"], WHO)
            reply = await chat.post("/ask", json={"text": "Show my full GitHub activity"})
            self.assertEqual(reply.status_code, 200, reply.text[:250])
            self.assertNotIn("secret", reply.text)
            self.assertEqual(reply.json()["tool"], "account_activity")
            projects, commits, activity = reply.json()["data"]["sections"]
            self.assertEqual([s["total"] for s in (projects, commits, activity)], [2, 2, 2])
            self.assertIn("Java (1)", projects["summary"])
            self.assertIn("across 2 repositories", activity["summary"])
            self.assertIn("community/project/commit/" + "a" * 40, activity["items"][1]["url"])
            self.assertTrue(commits["items"][1]["url"].startswith(f"https://github.com/{WHO}/two/commit/"))
            again = await chat.post("/ask", json={"text": "My GitHub overview"})
            self.assertEqual(again.json(), reply.json())
            self.assertEqual(len(calls), 3)

    async def test_repository_pagination_and_filters(self):
        def handler(request):
            page = request.url.params["page"]
            if page == "1":
                return httpx.Response(200, json=[project("a", 1), project("b", 2, "Java")],
                                      headers={"Link": '<https://untrusted.invalid/>; rel="next"'})
            self.assertEqual(request.url.host, "api.github.com")
            return httpx.Response(200, json=[project("b", 2, "Java"), project("c", 3),
                                            project("skip", 4, full_name="someone/else")])

        async with connect(transport=httpx.MockTransport(handler)) as gh:
            star = await report(gh, "stars", limit=2)
            self.assertEqual(star.total, 3)
            self.assertEqual(star.items[0].title, "c")
            self.assertEqual(star.next_page, 2)
            second = await report(gh, "stars", limit=2, page=2)
            self.assertIsNone(second.next_page)
            self.assertEqual(second.items[0].title, "a")
            filtered = await report(gh, "repositories", language="python")
            self.assertEqual([i.title for i in filtered.items], ["a", "c"])

    async def test_public_search_is_bounded_and_keeps_only_known_links(self):
        calls = []

        def handler(request):
            calls.append(request)
            if request.url.path == "/search/commits":
                return httpx.Response(200, json={"total_count": 12, "incomplete_results": True,
                                                "items": [commit("sample", 1)]})
            return httpx.Response(200, json={"total_count": 1, "items": [{
                "number": 9, "title": "Make it clearer", "state": "open", "updated_at": STAMP,
                "repository_url": "https://api.github.com/repos/help/project", "html_url": "https://bad.example/",
            }]})

        async with public(handler) as chat:
            reply = await chat.post("/ask", json={"text": "Show my latest 5 commit messages today"})
            data = reply.json()["data"]
            self.assertEqual(data["items"][0]["detail"], "Keep <code> as text.")
            self.assertIn("incomplete", data["note"])
            self.assertEqual(data["next_page"], 2)
            self.assertIn("author-date:", calls[0].url.params["q"])
            self.assertEqual(calls[0].url.params["per_page"], "5")
            self.assertEqual(calls[0].url.params["sort"], "author-date")
            for question, path, qualifier in [
                ("My open PRs", "pull", "author:" + WHO),
                ("Open issues across all my projects", "issues", "user:" + WHO),
            ]:
                reply = await chat.post("/ask", json={"text": question})
                self.assertEqual(reply.json()["data"]["items"][0]["url"], f"https://github.com/help/project/{path}/9")
                self.assertIn(qualifier, calls[-1].url.params["q"])
                self.assertNotIn("bad.example", reply.text)

    async def test_overview_shows_partial_outage_instead_of_zero(self):
        def handler(request):
            if request.url.path.endswith("/repos"):
                return httpx.Response(200, json=[project("one", 1)])
            return httpx.Response(429, text="sensitive response")

        async with public(handler) as chat:
            response = await chat.post("/ask", json={"text": "My activity"})
            self.assertEqual(response.status_code, 200)
            self.assertNotIn("sensitive response", response.text)
            data = response.json()["data"]
            self.assertEqual(len(data["sections"]), 1)
            self.assertIn("commits", data["note"])
            self.assertIn("activity", data["note"])
            error = await chat.post("/ask", json={"text": "show my latest commits"})
            self.assertEqual(error.status_code, 422)
            self.assertIn("rate limit", error.json()["error"])

    async def test_pinned_and_sample_chats_cannot_use_account_tool(self):
        transport = httpx.MockTransport(lambda request: self.fail("Unexpected network request"))
        async with connect(token="test-placeholder", transport=transport) as gh:
            with self.assertRaises(ValueError):
                create_server(gh, include_account=True)
            with self.assertRaises(GitHubError):
                await report(gh, "activity")
        for options in ({"token": "test-placeholder"}, {"repository": "org/fixed"}, {"demo": True}):
            app = create_app(**options)
            origin = "http://localhost:8765"
            async with httpx.AsyncClient(base_url=origin, transport=httpx.ASGITransport(app=app)) as chat:
                self.assertIsNone((await chat.get("/config")).json()["account"])
                denied = await chat.post("/ask", json={"text": "My activity", "scope": "account"},
                                         headers={"Origin": origin})
                self.assertEqual(denied.status_code, 403)

    async def test_unknown_scopes_and_private_links_fail_safely(self):
        def handler(request):
            return httpx.Response(200, json=[event(1, "../outside")])
        async with public(handler) as chat:
            for body in [{"scope": "account", "repository": "org/repo"}, {"scope": "account", "demo": True},
                         {"scope": "account", "ref": "main"}, {"scope": "other"}, {"account": "someone"}]:
                response = await chat.post("/ask", json={"text": "Show my timeline", **body})
                self.assertIn(response.status_code, (400, 403))
            broken = await chat.post("/ask", json={"text": "Show my timeline"})
            self.assertEqual(broken.status_code, 422)
            self.assertNotIn("outside", broken.text)

    async def test_profile_does_not_expose_personal_fields(self):
        def handler(request):
            self.assertEqual(request.url.path, f"/users/{WHO}")
            return httpx.Response(200, json={
                "login": WHO, "followers": 2, "following": 7, "public_repos": 4, "email": "private@example.org",
            })
        async with public(handler) as chat:
            profile = await chat.post("/ask", json={"text": "How many followers do I have?"})
            self.assertIn("2 followers", profile.json()["data"]["summary"])
            self.assertNotIn("private@example.org", profile.text)

    def test_india_day_and_week_boundaries(self):
        now = datetime.fromisoformat("2026-12-13T19:00:00+00:00")
        midnight = datetime.fromisoformat("2026-12-13T18:30:00+00:00")
        self.assertEqual(window("today", now), (midnight, now))
        self.assertEqual(window("this week", now), (midnight, now))
        self.assertEqual(window("yesterday", now)[1].astimezone(timezone.utc), midnight)

    def test_natural_questions_are_routed_without_forwarding_raw_text(self):
        for text, view in [
            ("How many public repos do I have?", "repositories"), ("What did I do this week?", "overview"),
            ("List my JavaScript projects", "repositories"), ("My most starred project", "stars"),
            ("My latest git message", "commits"), ("Show my public events", "activity"),
            ("Which languages do I use?", "languages"), ("My profile", "profile"),
        ]:
            with self.subTest(text=text):
                tool, args = account_route(Question(text=text))
                self.assertEqual(tool, "account_activity")
                self.assertEqual(args["view"], view)
                self.assertNotIn(text, str(args))
        for question in ("My private repositories", "Merge 2 PRs", "Show 30 commits", "my commits last year"):
            with self.assertRaises(ValueError):
                account_route(Question(text=question))

    def test_all_projects_and_all_states_are_separate_filters(self):
        for text, state, owned in [
            ("Issues across all my projects", "open", True),
            ("List all my pull requests", "all", False),
            ("Closed issues in my repositories", "closed", True),
        ]:
            with self.subTest(text=text):
                _, args = account_route(Question(text=text))
                self.assertEqual((args["state"], args["owned"]), (state, owned))
