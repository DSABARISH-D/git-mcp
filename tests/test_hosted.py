"""Check the public chat through real MCP sessions without using any network."""

import os
import unittest
from unittest.mock import patch

import httpx

from git_mcp.chat import create_app
from git_mcp.github import DEFAULT_REPOSITORY
from git_mcp.hosted import public_hosts
from git_mcp.questions import Question, route

HOST = "repo-chat.example.org"
ORIGIN = f"https://{HOST}"


def client(hosts=frozenset({HOST}), handler=None):
    app = create_app(public_hosts=hosts, transport=httpx.MockTransport(handler) if handler else None)
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url=ORIGIN, headers={"Origin": ORIGIN},
    )


class HostedTests(unittest.IsolatedAsyncioTestCase):
    async def test_only_assigned_hosts_and_no_personal_settings(self):
        with patch.dict(os.environ, {
            "VERCEL_PROJECT_PRODUCTION_URL": HOST,
            "VERCEL_URL": "build.example.org",
            "GIT_MCP_TOKEN": "test-placeholder", "GIT_MCP_REPO": "team/private",
        }, clear=True):
            self.assertEqual(public_hosts(), {HOST, "build.example.org"})
            async with client(public_hosts()) as chat:
                self.assertEqual((await chat.get("/")).status_code, 200)
                config = (await chat.get("/config")).json()
                self.assertTrue(config["hosted"])
                self.assertIsNone(config["model"])
                self.assertFalse(config["fixed"])
                self.assertEqual(config["repository"], DEFAULT_REPOSITORY)
                self.assertNotIn("test-placeholder", str(config))
                self.assertEqual((await chat.get("/config", headers={"Host": "offsite.org"})).status_code, 403)
        with patch.dict(os.environ, {}, clear=True):
            async with client(public_hosts()) as chat:
                self.assertEqual((await chat.get("/")).status_code, 403)
        for options in ({"token": "test-placeholder"}, {"model": "local"}, {"repository": "team/private"}):
            with self.assertRaises(ValueError):
                create_app(public_hosts=frozenset({HOST}), **options)

    async def test_hosted_requests_require_the_exact_https_origin(self):
        payload = {"demo": True, "text": "Get my latest commit message"}
        async with client() as chat:
            for headers in ({"Origin": "http://" + HOST}, {"Origin": "https://offsite.org"},
                            {"Origin": "null"}, {"Host": "127.0.0.1:8765"},
                            {"Host": "offsite.org", "X-Forwarded-Host": HOST}):
                response = await chat.post("/ask", json=payload, headers=headers)
                self.assertEqual(response.status_code, 403)
            response = await chat.post("/ask", json=payload)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.headers["cache-control"], "no-store")
            data = response.json()["data"]
            self.assertEqual(data["source"], "demo")
            self.assertEqual(len(data["commits"]), 1)
            self.assertEqual(data["commits"][0]["message"], "Fix overdue counts for books returned today")

    async def test_multiline_messages_are_bounded_and_linked_to_the_public_commit(self):
        calls = []

        def respond(request):
            calls.append(request)
            return httpx.Response(200, json=[
                {"sha": "a" * 40, "commit": {"message": "Update docs\n\nKeep <code> as text."}},
                {"sha": "b" * 40, "commit": {"message": "b" * 2001}},
            ])

        async with client(handler=respond) as chat:
            result = await chat.post("/ask", json={
                "text": "Retrieve the last 2 commit messages on main", "repository": "user/project",
            })
            self.assertEqual(result.status_code, 200)
            answer = result.json()
            self.assertEqual(answer["tool"], "recent_commits")
            first, second = answer["data"]["commits"]
            self.assertEqual(first["message"], "Update docs\n\nKeep <code> as text.")
            self.assertEqual(first["subject"], "Update docs")
            self.assertFalse(first["message_truncated"])
            self.assertEqual(first["url"], "https://github.com/user/project/commit/" + "a" * 40)
            self.assertEqual(len(second["message"]), 2000)
            self.assertTrue(second["message_truncated"])
        self.assertEqual(len(calls), 1)
        self.assertNotIn("authorization", calls[0].headers)
        self.assertEqual(calls[0].method, "GET")
        self.assertEqual(calls[0].url.host, "api.github.com")
        self.assertEqual(calls[0].url.path, "/repos/user/project/commits")
        self.assertEqual(dict(calls[0].url.params), {"sha": "main", "page": "1", "per_page": "2"})

    def test_message_wording_and_limits(self):
        for text, limit in (("Show 3 messages", 3), ("Latest git message", 1),
                            ("Last commit messages", 5), ("Retrieve the messages from GitHub", 5)):
            tool, args = route(Question(text=text))
            self.assertEqual(tool, "recent_commits")
            self.assertTrue(args["include_messages"])
            self.assertEqual(args["limit"], limit)
        for text in ("show 21 messages", "read private messages", "get my chat history"):
            with self.assertRaises(ValueError):
                route(Question(text=text))
        self.assertEqual(route(Question(text="read messages.py"))[0], "preview_file")
