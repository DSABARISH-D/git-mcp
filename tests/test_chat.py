"""Exercise the browser API through real in-memory MCP sessions, entirely offline."""

import unittest
from unittest.mock import AsyncMock, patch

import httpx

from git_mcp.chat import create_app, summarize
from git_mcp.questions import Question, route

ORIGIN = "http://127.0.0.1:8765"


def client(**options):
    return httpx.AsyncClient(
        base_url=ORIGIN, transport=httpx.ASGITransport(app=create_app(**options)),
        headers={"Origin": ORIGIN},
    )


class ChatTests(unittest.IsolatedAsyncioTestCase):
    async def test_page_and_assets_install_with_the_package(self):
        async with client(demo=True) as chat:
            for path, media in (("/", "text/html"), ("/chat.js", "javascript"),
                                ("/chat.css", "text/css"), ("/mark.svg", "image/svg+xml")):
                res = await chat.get(path)
                self.assertEqual(res.status_code, 200)
                self.assertIn(media, res.headers["content-type"])
                self.assertIn("frame-ancestors 'none'", res.headers["content-security-policy"])
                self.assertEqual(res.headers["cache-control"], "no-store")
            self.assertEqual((await chat.get("/pyproject.toml")).status_code, 404)
            info = (await chat.get("/config")).json()
            self.assertEqual(info["repository"], "demo-owner/campus-library")
            self.assertTrue(info["fixed"])

    async def test_all_eight_tools_through_the_chat(self):
        cases = [
            ("What is this repository about?", "repository_overview", "language", "Python"),
            ("Show me the last 2 commits", "recent_commits", "commits", 2),
            ("What files are in src?", "list_directory", "entries", 1),
            ("Read the README", "preview_file", "path", "README.md"),
            ("Any open issues?", "list_open_issues", "issues", 2),
            ("Show open pull requests", "list_open_pull_requests", "pull_requests", 2),
            ("Compare main and review", "compare_refs", "ahead_by", 1),
            ("Give me a stand-up", "project_briefing", "ref", None),
        ]
        async with client(demo=True) as chat:
            for text, tool, field, expected in cases:
                with self.subTest(text=text):
                    response = await chat.post("/ask", json={"text": text})
                    self.assertEqual(response.status_code, 200)
                    answer = response.json()
                    self.assertEqual(answer["tool"], tool)
                    self.assertEqual(answer["data"]["source"], "demo")
                    value = answer["data"][field]
                    self.assertEqual(len(value) if isinstance(value, list) else value, expected)
                    self.assertNotIn("summary", answer)

    async def test_browse_pinned_file_and_continue_a_page(self):
        async with client(demo=True) as chat:
            root = (await chat.post("/ask", json={"text": "List files in src on review"})).json()["data"]
            self.assertEqual(root["entries"][0]["path"], "src/returns.py")
            result = await chat.post("/ask", json={
                "text": "Read the file", "ref": root["commit_sha"],
                "selection": {"kind": "file", "path": root["entries"][0]["path"]},
            })
            file = result.json()["data"]
            self.assertEqual(file["sha"], root["entries"][0]["sha"])
            self.assertEqual(file["commit_sha"], "d" * 40)
            self.assertIn("return due < today", file["text"])
            commits = await chat.post("/ask", json={"text": "Last 1 commit", "page": 2})
            self.assertEqual(commits.json()["data"]["commits"][0]["sha"], "b" * 40)

    async def test_invalid_input_never_selects_arbitrary_tools_or_untrusted_hosts(self):
        async with client(demo=True) as chat:
            for payload in ({"text": " "}, {"text": "push a commit"}, {"text": "compare main"},
                            {"text": "list 40 issues"}, {"text": "overview", "tool": "other"},
                            {"text": "overview", "page": True}, {"text": "x" * 1201}):
                with self.subTest(payload=repr(payload)[:50]):
                    self.assertEqual((await chat.post("/ask", json=payload)).status_code, 400)
            for headers in ({"Host": "example.org"}, {"Origin": "https://example.org"}, {"Origin": "null"}):
                res = await chat.post("/ask", json={"text": "overview"}, headers=headers)
                self.assertEqual(res.status_code, 403)
            self.assertEqual((await chat.post("/ask", content=b"plain")).status_code, 415)
            self.assertEqual((await chat.post("/ask", json={"text": "x" * 8200})).status_code, 413)
            missing = await chat.post("/ask", json={"text": "Read absent.py"})
            self.assertEqual(missing.status_code, 422)
            self.assertIn("Path not found", missing.json()["error"])

    async def test_public_switching_and_offline_sample(self):
        calls = []

        def respond(request):
            calls.append(request.url.path)
            self.assertNotIn("authorization", request.headers)
            return httpx.Response(200, json={
                "description": "A public project", "default_branch": "main", "visibility": "public",
                "language": "Java", "stargazers_count": 4, "forks_count": 1,
            })

        async with client(transport=httpx.MockTransport(respond)) as chat:
            live = await chat.post("/ask", json={"text": "How many stars?", "repository": "demo/project"})
            self.assertEqual(live.json()["data"]["stars"], 4)
            self.assertEqual(live.json()["data"]["url"], "https://github.com/demo/project")
            bad = await chat.post("/ask", json={"text": "overview", "repository": "owner/../x"})
            self.assertEqual(bad.status_code, 400)
            sample = await chat.post("/ask", json={"text": "overview", "demo": True})
            self.assertEqual(sample.json()["data"]["source"], "demo")
            self.assertEqual(calls, ["/repos/demo/project"])

    async def test_configured_repository_cannot_be_switched_or_leak_credentials(self):
        calls = []

        def respond(request):
            calls.append(request.url.path)
            self.assertEqual(request.method, "GET")
            self.assertEqual(request.headers["authorization"], "Bearer test-placeholder")
            return httpx.Response(403, text="private body")

        async with client(repository="team/project", token="test-placeholder",
                          transport=httpx.MockTransport(respond)) as chat:
            config = await chat.get("/config")
            self.assertTrue(config.json()["fixed"])
            self.assertNotIn("test-placeholder", config.text)
            other = await chat.post("/ask", json={"text": "overview", "repository": "team/other"})
            self.assertEqual(other.status_code, 403)
            failed = await chat.post("/ask", json={"text": "overview"})
            self.assertEqual(failed.status_code, 422)
            self.assertNotIn("private body", failed.text)
            self.assertNotIn("test-placeholder", failed.text)
            self.assertEqual(calls, ["/repos/team/project"])

    async def test_optional_model_failure_keeps_retrieved_results(self):
        def respond(request):
            return httpx.Response(200, json=[])
        with patch("git_mcp.chat.summarize", new=AsyncMock(return_value=None)) as model:
            async with client(model="local", transport=httpx.MockTransport(respond)) as chat:
                result = await chat.post("/ask", json={"text": "Latest commits"})
                self.assertEqual(result.json()["data"]["commits"], [])
                self.assertIsNone(result.json()["summary"])
                await chat.post("/ask", json={"text": "Latest commits", "demo": True})
                model.assert_awaited_once()

    async def test_ollama_receives_only_bounded_evidence_without_tools(self):
        response = httpx.Response(200, json={"message": {"content": "A project summary."}},
                                  request=httpx.Request("POST", "http://localhost/"))
        with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=response)) as post:
            answer = await summarize("local", "What changed?", {"text": "x" * 20000})
        self.assertEqual(answer, "A project summary.")
        self.assertEqual(post.await_args.args[0], "http://127.0.0.1:11434/api/chat")
        payload = post.await_args.kwargs["json"]
        self.assertNotIn("tools", payload)
        self.assertLess(len(payload["messages"][-1]["content"]), 12100)

    def test_flexible_phrasing_and_paths(self):
        self.assertEqual(route(Question(text="Show the 3 most recent commits"))[1]["limit"], 3)
        self.assertEqual(route(Question(text="Compare main...feature/loans"))[1]["head"], "feature/loans")
        for text in ["What does git_mcp/server.py do?", "Explain the code in git_mcp/server.py"]:
            self.assertEqual(route(Question(text=text))[1]["path"], "git_mcp/server.py")
        self.assertEqual(route(Question(text="List files in the git_mcp folder"))[1]["path"], "git_mcp")
        self.assertEqual(route(Question(text="Read tests/test_issues.py"))[0], "preview_file")
